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

# Mobile me +91 nahi hai to khud jod do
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
        # Step 2 - MPIN Validate, bina iske quotes nahi aayenge
        if NEO_MPIN:
            resp2 = client.totp_validate(mpin=NEO_MPIN)
            print("MPIN VALIDATE:", resp2, flush=True)
        logged_in = True
        return True
    except Exception as e:
        print("LOGIN FAILED:", e, flush=True)
        logged_in = False
        return False

def fetch_loop():
    global quotes_data
    while True:
        try:
            if not logged_in:
                login()
            if logged_in:
                try:
                    q = client.quotes(instrument_tokens=[
                        {"instrument_token": "26000", "exchange_segment": "nse_cm"},
                        {"instrument_token": "26009", "exchange_segment": "nse_cm"},
                        {"instrument_token": "26037", "exchange_segment": "bse_cm"},
                    ], quote_type="all")
                    print("QUOTES:", q, flush=True)
                    # Response se price nikalne ki koshish
                    data = q.get("data", []) if isinstance(q, dict) else []
                    for item in data:
                        token = str(item.get("instrument_token", ""))
                        ltp = item.get("ltp") or item.get("last_traded_price") or 0
                        if token == "26000":
                            quotes_data["NIFTY"] = ltp
                        elif token == "26009":
                            quotes_data["BANKNIFTY"] = ltp
                        elif token == "26037":
                            quotes_data["SENSEX"] = ltp
                    quotes_data["time"] = time.strftime("%H:%M:%S")
                except Exception as e:
                    print("QUOTE FAILED:", e, flush=True)
                    # Token expire ho gaya to dobara login
                    login()
        except Exception as e:
            print("LOOP ERROR:", e, flush=True)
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
