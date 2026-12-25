import os, time, json, threading, pyotp
from flask import Flask, jsonify
from neo_api_client import NeoAPI

app = Flask(__name__)
LATEST = {"NIFTY": 0, "BANKNIFTY": 0, "SENSEX": 0, "time": ""}

client = NeoAPI(consumer_key=os.environ.get("NEO_CONSUMER_KEY"))

def login():
    totp = pyotp.TOTP(os.environ.get("NEO_TOTP_SECRET")).now()
    client.totp_login(
        mobile_number=os.environ.get("NEO_MOBILE"),
        ucc=os.environ.get("NEO_UCC"),
        totp=totp
    )
    print("View Login OK - Sirf Price, Trade NAHI")

def fetch_loop():
    login()
    while True:
        try:
            # Kotak se Live Price
            n = client.quotes(instrument_token="26000", exchange_segment="nse_cm")
            b = client.quotes(instrument_token="26009", exchange_segment="nse_cm")
            s = client.quotes(instrument_token="26065", exchange_segment="nse_cm")
            LATEST["NIFTY"] = float(n[0]['ltp'])
            LATEST["BANKNIFTY"] = float(b[0]['ltp'])
            LATEST["SENSEX"] = float(s[0]['ltp'])
            LATEST["time"] = time.strftime("%H:%M:%S")
        except Exception as e:
            print("Retry", e)
            try:
                login()
            except:
                pass
        time.sleep(1)

threading.Thread(target=fetch_loop, daemon=True).start()

@app.route("/")
def home():
    return jsonify(LATEST)

@app.route("/live_price.json")
def price():
    return jsonify(LATEST)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
