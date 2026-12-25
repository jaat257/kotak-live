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
    # --- OI ---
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

# OI के लिए - पिछला Total याद रखेंगे ताकि Change % निकाल सकें
prev_total_oi = None

def parse_chain(chain):
    # Kotak option_chain अलग-अलग format में आता है, इसलिए सब handle किया है
    rows = []
    if isinstance(chain, dict):
        rows = chain.get("data") or chain.get("optionChain") or chain.get("result") or []
        if isinstance(rows, dict):
            rows = rows.get("data") or []
    elif isinstance(chain, list):
        rows = chain
    return rows

def fetch_oi():
    global prev_total_oi
    try:
        # 1. Expiry निकालो - सबसे नजदीक वाली
        expiry = None
        try:
            exps = client.expiries(exchange_segment="nse_fo", underlying="NIFTY")
            if isinstance(exps, dict):
                exps = exps.get("data") or exps.get("result") or []
            if exps and isinstance(exps, list):
                # पहली expiry = nearest
                first = exps[0]
                expiry = first.get("expiryDate") if isinstance(first, dict) else str(first)
        except Exception as e:
            print("EXPIRY FAILED:", e, flush=True)

        # 2. Option Chain माँगो
        chain = None
        try:
            # नया SDK: option_chain
            if expiry:
                chain = client.option_chain(exchange_segment="nse_fo", underlying="NIFTY", expiry_date=expiry)
            else:
                chain = client.option_chain(exchange_segment="nse_fo", underlying="NIFTY")
        except Exception as e:
            print("OPTION_CHAIN FAILED, try alt:", e, flush=True)
            try:
                chain = client.option_chain(underlying="NIFTY", expiry_date=expiry) if expiry else client.option_chain(underlying="NIFTY")
            except Exception as e2:
                print("OPTION_CHAIN ALT FAILED:", e2, flush=True)
                return

        rows = parse_chain(chain)
        if not rows:
            print("CHAIN EMPTY:", str(chain)[:500], flush=True)
            return

        ce_oi = pe_oi = 0
        max_pain = 0
        max_pain_val = -1

        for r in rows:
            if not isinstance(r, dict):
                continue
            # strike
            strike = r.get("strikePrice") or r.get("strike") or r.get("strike_price") or 0
            try:
                strike = float(strike)
            except:
                strike = 0
            # CE / PE अलग-अलग key में हो सकते हैं
            ce = r.get("call") or r.get("CE") or r.get("ce") or {}
            pe = r.get("put") or r.get("PE") or r.get("pe") or {}
            # अगर row खुद ही CE या PE है
            if not ce and not pe:
                otype = str(r.get("optionType") or r.get("type") or "").upper()
                oi = r.get("openInterest") or r.get("oi") or r.get("open_interest") or 0
                try:
                    oi = int(float(oi))
                except:
                    oi = 0
                if "CE" in otype or "CALL" in otype:
                    ce_oi += oi
                elif "PE" in otype or "PUT" in otype:
                    pe_oi += oi
                continue

            def get_oi(d):
                if not isinstance(d, dict):
                    return 0
                v = d.get("openInterest") or d.get("oi") or d.get("open_interest") or 0
                try:
                    return int(float(v))
                except:
                    return 0

            c_oi = get_oi(ce)
            p_oi = get_oi(pe)
            ce_oi += c_oi
            pe_oi += p_oi

            # Max Pain = CE+PE सबसे ज्यादा जहाँ है
            total = c_oi + p_oi
            if total > max_pain_val:
                max_pain_val = total
                max_pain = strike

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
        # Guru 10 के लिए short नाम भी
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
                            instrument_tokens=[
                                {"instrument_token": name, "exchange_segment": segment}
                            ],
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
                # OI हर 15 sec में एक बार - Rate Limit से बचने के लिए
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
