import os
import time
import threading
import pyotp
from flask import Flask, jsonify
from neo_api_client import NeoAPI

app = Flask(__name__)

@app.after_request
def add_cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "*"
    resp.headers["Access-Control-Allow-Methods"] = "*"
    return resp

NEO_CONSUMER_KEY = os.getenv("NEO_CONSUMER_KEY")
NEO_MOBILE = os.getenv("NEO_MOBILE")
NEO_UCC = os.getenv("NEO_UCC")
NEO_TOTP_SECRET = os.getenv("NEO_TOTP_SECRET")
NEO_MPIN = os.getenv("NEO_MPIN")

if NEO_MOBILE and not NEO_MOBILE.startswith("+"):
    NEO_MOBILE = "+91" + NEO_MOBILE

client = NeoAPI(consumer_key=NEO_CONSUMER_KEY, environment="prod")
logged_in = False
quotes_data = {
    "NIFTY": 0, "BANKNIFTY": 0, "SENSEX": 0, "time": "",
    "NIFTY_CE_OI": 0, "NIFTY_PE_OI": 0, "NIFTY_PCR": 0,
    "NIFTY_OI_CHANGE_PCT": 0, "NIFTY_MAX_PAIN": 0,
    "OI": 0, "PCR": 0, "OI_CHANGE_PCT": 0,
}

def login():
    global client, logged_in
    try:
        totp = pyotp.TOTP(NEO_TOTP_SECRET).now()
        resp = client.totp_login(mobile_number=NEO_MOBILE, ucc=NEO_UCC, totp=totp)
        print("TOTP LOGIN:", resp, flush=True)
        if NEO_MPIN:
            resp2 = client.totp_validate(mpin=NEO_MPIN)
            print("MPIN VALIDATE:", resp2, flush=True)
        logged_in = True
        return True
    except Exception as e:
        print("LOGIN FAILED:", e, flush=True)
        logged_in = False
        return False

SYMBOLS = [
    ("NIFTY", "nse_cm", "Nifty 50"),
    ("BANKNIFTY", "nse_cm", "Nifty Bank"),
    ("SENSEX", "bse_cm", "SENSEX"),
]

prev_total_oi = None

def get_oi_from_item(item):
    # Kotak format: quote -> oi -> cur
    # Fallback: oi / openInterest सीधा
    try:
        q = item.get("quote") or {}
        if isinstance(q, dict):
            oi_obj = q.get("oi")
            if isinstance(oi_obj, dict):
                return int(float(oi_obj.get("cur") or 0))
            if oi_obj:
                return int(float(oi_obj))
        v = item.get("openInterest") or item.get("oi") or item.get("open_interest") or 0
        if isinstance(v, dict):
            v = v.get("cur") or 0
        return int(float(v))
    except:
        return 0

def get_strike(item):
    v = item.get("strkPrc") or item.get("strikePrice") or item.get("strike") or 0
    try:
        return float(v)
    except:
        return 0

def fetch_oi():
    global prev_total_oi
    try:
        # Expiry की जरूरत नहीं - बिना expiry के nearest chain आ जाती है
        chain = None
        try:
            chain = client.option_chain("nse_fo", "NIFTY")
        except Exception as e:
            print("OPTION_CHAIN FAILED:", e, flush=True)
            return

        if not isinstance(chain, dict):
            print("CHAIN NOT DICT:", str(chain)[:300], flush=True)
            return

        # Kotak का असली format: chain = {'call': [...], 'put': [...]}
        calls = chain.get("call") or chain.get("CE") or []
        puts = chain.get("put") or chain.get("PE") or []
        print(f"CHAIN GOT: calls={len(calls)} puts={len(puts)}", flush=True)

        # अगर पुराना format हुआ तो data में होगा
        if not calls and not puts:
            rows = chain.get("data") or chain.get("optionChain") or []
            for r in rows:
                if not isinstance(r, dict):
                    continue
                ce = r.get("call") or {}
                pe = r.get("put") or {}
                calls.append(ce) if ce else None
                puts.append(pe) if pe else None
            print(f"OLD FORMAT rows={len(rows)}", flush=True)

        ce_oi = sum(get_oi_from_item(x) for x in calls if isinstance(x, dict))
        pe_oi = sum(get_oi_from_item(x) for x in puts if isinstance(x, dict))

        # Max Pain - हर strike पर CE+PE जोड़ के
        pain_map = {}
        for x in calls:
            if isinstance(x, dict):
                s = get_strike(x)
                pain_map[s] = pain_map.get(s, 0) + get_oi_from_item(x)
        for x in puts:
            if isinstance(x, dict):
                s = get_strike(x)
                pain_map[s] = pain_map.get(s, 0) + get_oi_from_item(x)
        max_pain = max(pain_map, key=pain_map.get) if pain_map else 0

        total_oi = ce_oi + pe_oi
        pcr = round(pe_oi / ce_oi, 3) if ce_oi else 0
        chg = 0
        if prev_total_oi and prev_total_oi > 0:
            chg = round((total_oi - prev_total_oi) / prev_total_oi * 100, 2)
        prev_total_oi = total_oi

        quotes_data["NIFTY_CE_OI"] = ce_oi
        quotes_data["NIFTY_PE_OI"] = pe_oi
        quotes_data["NIFTY_PCR"] = pcr
        quotes_data["NIFTY_OI_CHANGE_PCT"] = chg
        quotes_data["NIFTY_MAX_PAIN"] = max_pain
        quotes_data["OI"] = total_oi
        quotes_data["PCR"] = pcr
        quotes_data["OI_CHANGE_PCT"] = chg
        print(f"OI OK: CE={ce_oi} PE={pe_oi} PCR={pcr} CHG={chg}% MAXPAIN={max_pain}", flush=True)
    except Exception as e:
        print("FETCH OI ERROR:", e, flush=True)

def fetch_loop():
    global quotes_data
    oi_counter = 0
    while True:
        try:
            if not logged_in:
                login()
            if logged_in:
                for key, segment, name in SYMBOLS:
                    try:
                        q = client.quotes(
                            instrument_tokens=[{"instrument_token": name, "exchange_segment": segment}],
                            quote_type="all",
                        )
                        if isinstance(q, list):
                            data = q
                        elif isinstance(q, dict):
                            data = q.get("data", []) or []
                            if isinstance(data, dict):
                                data = [data]
                        else:
                            data = []
                        for item in data:
                            if not isinstance(item, dict):
                                continue
                            raw = item.get("ltp") or item.get("last_traded_price") or item.get("lastPrice") or item.get("close") or 0
                            try:
                                ltp = float(raw)
                            except:
                                ltp = 0
                            if ltp:
                                quotes_data[key] = ltp
                    except Exception as e:
                        print(f"QUOTE FAILED {key}:", e, flush=True)
                oi_counter += 1
                if oi_counter % 3 == 0:
                    fetch_oi()
                quotes_data["time"] = time.strftime("%H:%M:%S")
        except Exception as e:
            print("LOOP ERROR:", e, flush=True)
            login()
        time.sleep(5)

@app.route("/")
def home():
    return jsonify(quotes_data)

@app.route("/live_price.json")
def live_price():
    return jsonify(quotes_data)

@app.route("/status")
def status():
    return jsonify({"logged_in": logged_in, "quotes": quotes_data})

if __name__ == "__main__":
    threading.Thread(target=fetch_loop, daemon=True).start()
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
