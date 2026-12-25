import os
import time
import threading
import pyotp
from flask import Flask, jsonify
from neo_api_client import NeoAPI

app = Flask(__name__)

NEO_CONSUMER_KEY = os.getenv("NEO_CONSUMER_KEY")
NEO_MOBILE = os.getenv("NEO_MOBILE")
NEO_UCC = os.getenv("NEO_UCC")
NEO_TOTP_SECRET = os.getenv("NEO_TOTP_SECRET")
NEO_MPIN = os.getenv("NEO_MPIN")

if NEO_MOBILE and not NEO_MOBILE.startswith("+"):
    NEO_MOBILE = "+91" + NEO_MOBILE

client = NeoAPI(consumer_key=NEO_CONSUMER_KEY, environment="prod")
logged_in = False
quotes_data = {"NIFTY": 0, "BANKNIFTY": 0, "SENSEX": 0, "time": ""}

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

# Ek-ek karke maango, taaki ek galat ho to baaki 2 ki price aa jaaye
SYMBOLS = [
    ("NIFTY", "nse_cm", "Nifty 50"),
    ("BANKNIFTY", "nse_cm", "Nifty Bank"),
    ("SENSEX", "bse_cm", "SENSEX"),
]

def fetch_loop():
    global quotes_data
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
                        print(f"QUOTE {key}:", q, flush=True)
                        data = q.get("data", []) if isinstance(q, dict) else []
                        for item in data:
                            ltp = item.get("ltp") or item.get("last_traded_price") or item.get("lastPrice") or 0
                            if ltp:
                                quotes_data[key] = ltp
                    except Exception as e:
                        print(f"QUOTE FAILED {key}:", e, flush=True)
                quotes_data["time"] = time.strftime("%H:%M:%S")
        except Exception as e:
            print("LOOP ERROR:", e, flush=True)
            login()
        time.sleep(5)

@app.route("/")
def home():
    return jsonify(quotes_data)

@app.route("/status")
def status():
    return jsonify({"logged_in": logged_in, "quotes": quotes_data})

if __name__ == "__main__":
    threading.Thread(target=fetch_loop, daemon=True).start()
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
