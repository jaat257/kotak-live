import os, re, time, threading, pyotp, requests, json, csv, io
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
    "NIFTY_CE_OI": 0, "NIFTY_PE_OI": 0, "NIFTY_PCR": 0, "NIFTY_OI_CHANGE_PCT": 0, "NIFTY_MAX_PAIN": 0,
    "BANKNIFTY_CE_OI": 0, "BANKNIFTY_PE_OI": 0, "BANKNIFTY_PCR": 0, "BANKNIFTY_OI_CHANGE_PCT": 0, "BANKNIFTY_MAX_PAIN": 0,
    "SENSEX_CE_OI": 0, "SENSEX_PE_OI": 0, "SENSEX_PCR": 0, "SENSEX_OI_CHANGE_PCT": 0, "SENSEX_MAX_PAIN": 0,
    "OI": 0, "PCR": 0, "OI_CHANGE_PCT": 0,
    "FII_NET": 0, "DII_NET": 0, "FII_BUY": 0, "FII_SELL": 0, "DII_BUY": 0, "DII_SELL": 0, "FII_DATE": "",
    "VIX": 0, "VIX_REAL": 0,
    "VOLUME": 0, "NIFTY_VOLUME": 0, "BANKNIFTY_VOLUME": 0, "SENSEX_VOLUME": 0,
    "NIFTY_FUT_VOLUME": 0, "BANKNIFTY_FUT_VOLUME": 0, "SENSEX_FUT_VOLUME": 0,
    "NIFTY_OPEN": 0, "NIFTY_PREV_CLOSE": 0, "NIFTY_GAP_PCT": 0,
    "BANKNIFTY_OPEN": 0, "BANKNIFTY_PREV_CLOSE": 0, "BANKNIFTY_GAP_PCT": 0,
    "SENSEX_OPEN": 0, "SENSEX_PREV_CLOSE": 0, "SENSEX_GAP_PCT": 0,
    "NIFTY_PDH": 0, "NIFTY_PDL": 0, "NIFTY_HIGH": 0, "NIFTY_LOW": 0,
    "BANKNIFTY_PDH": 0, "BANKNIFTY_PDL": 0, "BANKNIFTY_HIGH": 0, "BANKNIFTY_LOW": 0,
    "SENSEX_PDH": 0, "SENSEX_PDL": 0, "SENSEX_HIGH": 0, "SENSEX_LOW": 0,
    "PDH": 0, "PDL": 0,
    "ADVANCES": 0, "DECLINES": 0,
    "TREND_15M": "WAIT", "NIFTY_TREND_15M": "WAIT", "BANKNIFTY_TREND_15M": "WAIT",
    "PRICE_15M_AGO": 0,
    "STOCKS": {}, "STOCKS_TIME": "", "STOCKS_COUNT": 0, "STOCKS_DEBUG": "", "STOCKS_SOURCE": "KOTAK-AUTO-TOKEN",
}
STOCK_25 = ["RELIANCE","HDFCBANK","ICICIBANK","SBIN","INFY","TCS","TATAMOTORS","TITAN","TATASTEEL","JSWSTEEL","ADANIENT","ADANIPORTS","BAJFINANCE","LT","NTPC","POWERGRID","ONGC","TATAPOWER","BHEL","SUZLON","YESBANK","IDEA","RVNL","BEL","IRFC"]
_stock_prev_close = {}
_stock_token_map = {}
price_history = {"NIFTY": [], "BANKNIFTY": [], "SENSEX": []}
_prev_day_file = "prev_day.json"
_prev_day = {"NIFTY": {"hi": 0, "lo": 0, "close": 0}, "BANKNIFTY": {"hi": 0, "lo": 0, "close": 0}, "SENSEX": {"hi": 0, "lo": 0, "close": 0}}
_day_track = {"NIFTY": {"hi": 0, "lo": 0, "date": ""}, "BANKNIFTY": {"hi": 0, "lo": 0, "date": ""}, "SENSEX": {"hi": 0, "lo": 0, "date": ""}}
try:
    if os.path.exists(_prev_day_file):
        _prev_day = json.load(open(_prev_day_file))
except:
    pass
def _save_prev_day():
    try:
        json.dump(_prev_day, open(_prev_day_file, "w"))
    except:
        pass
def _today_str():
    return time.strftime("%Y-%m-%d")
def _update_day_and_prev(sym, ltp, high, low, prev_close):
    today = _today_str()
    tr = _day_track.get(sym, {"hi": 0, "lo": 0, "date": ""})
    if tr.get("date") != today:
        if tr.get("hi") and tr.get("lo"):
            _prev_day[sym] = {"hi": tr["hi"], "lo": tr["lo"], "close": prev_close or _prev_day.get(sym, {}).get("close", 0)}
            _save_prev_day()
        _day_track[sym] = {"hi": ltp, "lo": ltp, "date": today}
        tr = _day_track[sym]
    if ltp:
        if not tr["hi"] or ltp > tr["hi"]: tr["hi"] = ltp
        if not tr["lo"] or ltp < tr["lo"]: tr["lo"] = ltp
    pd = _prev_day.get(sym, {})
    if pd.get("hi"): quotes_data[f"{sym}_PDH"] = pd["hi"]
    if pd.get("lo"): quotes_data[f"{sym}_PDL"] = pd["lo"]
    if pd.get("close"): quotes_data[f"{sym}_PREV_CLOSE"] = pd["close"]
    if sym == "NIFTY":
        if pd.get("hi"): quotes_data["PDH"] = pd["hi"]
        if pd.get("lo"): quotes_data["PDL"] = pd["lo"]
    if tr.get("hi"): quotes_data[f"{sym}_HIGH"] = tr["hi"]
    if tr.get("lo"): quotes_data[f"{sym}_LOW"] = tr["lo"]
    return
_prev_day_date = {"date": ""}
def fetch_prev_day_daily():
    today = time.strftime("%Y-%m-%d")
    if _prev_day_date.get("date") == today:
        return
    if quotes_data.get("NIFTY_PDH") and quotes_data.get("NIFTY_PDH") != 0:
        if _prev_day.get("NIFTY", {}).get("date") == today:
            return
    try:
        headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json", "Accept-Language": "en-US,en;q=0.9", "Referer": "https://www.nseindia.com/"}
        s = requests.Session()
        try:
            s.get("https://www.nseindia.com", headers=headers, timeout=10)
        except:
            pass
        import datetime
        yesterday = (datetime.datetime.now() - datetime.timedelta(days=1)).strftime("%d-%m-%Y")
        for sym, nse_name in [("NIFTY", "NIFTY 50"), ("BANKNIFTY", "NIFTY BANK")]:
            try:
                url = f"https://www.nseindia.com/api/historical/indices?indexType={nse_name.replace(' ', '%20')}&from=01-12-2026&to={yesterday}"
                r = s.get(url, headers=headers, timeout=15)
                if r.status_code == 200:
                    j = r.json()
                    data = j.get("data", {}).get("indexCloseOnlineRecords", []) or j.get("data", [])
                    if data:
                        last = data[-1]
                        hi = float(last.get("EOD_HIGH_INDEX_VAL") or last.get("high") or 0)
                        lo = float(last.get("EOD_LOW_INDEX_VAL") or last.get("low") or 0)
                        cl = float(last.get("EOD_CLOSE_INDEX_VAL") or last.get("close") or 0)
                        if hi and lo and cl:
                            _prev_day[sym] = {"hi": hi, "lo": lo, "close": cl, "date": today}
                            quotes_data[f"{sym}_PDH"] = hi
                            quotes_data[f"{sym}_PDL"] = lo
                            quotes_data[f"{sym}_PREV_CLOSE"] = cl
                            if sym == "NIFTY":
                                quotes_data["PDH"] = hi
                                quotes_data["PDL"] = lo
                            _save_prev_day()
                            print(f"CPR DAILY AUTO {sym}: PDH={hi} PDL={lo} PREV={cl} DATE={yesterday}", flush=True)
            except Exception as e:
                print(f"CPR DAILY FAIL {sym}:", e, flush=True)
        _prev_day_date["date"] = today
        for sym in ["NIFTY", "BANKNIFTY", "SENSEX"]:
            if not quotes_data.get(f"{sym}_PDH"):
                tr = _day_track.get(sym, {})
                if tr.get("hi") and tr.get("lo"):
                    quotes_data[f"{sym}_PDH"] = tr["hi"]
                    quotes_data[f"{sym}_PDL"] = tr["lo"]
                    print(f"CPR FALLBACK {sym}: PDH={tr['hi']} PDL={tr['lo']} - Tracked se", flush=True)
    except Exception as e:
        print("CPR DAILY AUTO FAIL:", e, flush=True)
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
SYMBOLS = [("NIFTY","nse_cm","Nifty 50"),("BANKNIFTY","nse_cm","Nifty Bank"),("SENSEX","bse_cm","SENSEX")]
VIX_SYMBOLS = [("VIX","nse_cm","India VIX"),("VIX","nse_cm","Nifty VIX"),("VIX","nse_cm","INDIA VIX")]
FUT_SYMBOLS = [("NIFTY","nse_fo","NIFTY31DEC26FUT"),("BANKNIFTY","nse_fo","BANKNIFTY31DEC26FUT"),("SENSEX","bse_fo","SENSEX31DEC26FUT")]
prev_oi_map = {}
def get_oi_from_item(item):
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
def get_num(item, keys):
    for k in keys:
        try:
            v = item.get(k)
            if isinstance(v, dict):
                v = v.get("cur") or v.get("value") or 0
            if v:
                f = float(v)
                if f != 0:
                    return f
        except:
            pass
    try:
        q = item.get("quote") or {}
        if isinstance(q, dict):
            for k in keys:
                v = q.get(k)
                if v:
                    try:
                        f = float(v)
                        if f != 0:
                            return f
                    except:
                        pass
    except:
        pass
    return 0
def get_strike(item):
    for k in ["strkPrc","strikePrice","strike","stkPrc","strike_price","strk"]:
        v = item.get(k)
        if v:
            try:
                f = float(v)
                if f > 0: return f
            except: pass
    inst = str(item.get("inst") or item.get("symbol") or "")
    m = re.findall(r"(\d{4,6})(CE|PE)$", inst)
    if m:
        try: return float(m[0][0])
        except: pass
    return 0
def calc_trend_15m(sym):
    try:
        hist = price_history.get(sym, [])
        if len(hist) < 2:
            return "WAIT"
        now = time.time()
        now_price = hist[-1][1]
        old = None
        for t, p in hist:
            if now - t >= 900:
                old = p
            else:
                break
        if old is None or old == 0:
            old = hist[0][1]
        if now_price > old:
            return "UP"
        elif now_price < old:
            return "DOWN"
        else:
            return "WAIT"
    except:
        return "WAIT"
def fetch_oi_one(symbol):
    seg = "bse_fo" if symbol == "SENSEX" else "nse_fo"
    try:
        chain = client.option_chain(seg, symbol)
        if not isinstance(chain, dict): return
        calls = chain.get("call") or chain.get("CE") or []
        puts = chain.get("put") or chain.get("PE") or []
        if not calls and not puts:
            rows = chain.get("data") or []
            for r in rows:
                if isinstance(r, dict):
                    if r.get("call"): calls.append(r.get("call"))
                    if r.get("put"): puts.append(r.get("put"))
        ce_oi = sum(get_oi_from_item(x) for x in calls if isinstance(x, dict))
        pe_oi = sum(get_oi_from_item(x) for x in puts if isinstance(x, dict))
        pain_map = {}
        for x in calls:
            if isinstance(x, dict):
                s = get_strike(x)
                if s: pain_map[s] = pain_map.get(s, 0) + get_oi_from_item(x)
        for x in puts:
            if isinstance(x, dict):
                s = get_strike(x)
                if s: pain_map[s] = pain_map.get(s, 0) + get_oi_from_item(x)
        max_pain = max(pain_map, key=pain_map.get) if pain_map else 0
        total = ce_oi + pe_oi
        pcr = round(pe_oi / ce_oi, 3) if ce_oi else 0
        prev = prev_oi_map.get(symbol)
        chg = round((total - prev) / prev * 100, 2) if prev and prev > 0 else 0
        prev_oi_map[symbol] = total
        quotes_data[f"{symbol}_CE_OI"] = ce_oi
        quotes_data[f"{symbol}_PE_OI"] = pe_oi
        quotes_data[f"{symbol}_PCR"] = pcr
        quotes_data[f"{symbol}_OI_CHANGE_PCT"] = chg
        quotes_data[f"{symbol}_MAX_PAIN"] = max_pain
        if symbol == "NIFTY":
            quotes_data["OI"] = total
            quotes_data["PCR"] = pcr
            quotes_data["OI_CHANGE_PCT"] = chg
        print(f"OI OK {symbol} [{seg}]: CE={ce_oi} PE={pe_oi} PCR={pcr} MAXPAIN={max_pain}", flush=True)
    except Exception as e:
        print(f"FETCH OI ERROR {symbol}:", e, flush=True)
def fetch_oi_all():
    for sym in ["NIFTY","BANKNIFTY","SENSEX"]:
        fetch_oi_one(sym)
# ===== 25 STOCK - AUTO TOKEN - ALAG THREAD - NIFTY KO NAHI CHHEDEGA =====
def _load_token_map():
    # Ek baar hi load hoga - Scripmaster se - NIFTY ko slow nahi karega
    global _stock_token_map
    if _stock_token_map:
        return _stock_token_map
    urls = [
        "https://e21.kotaksecurities.com/scripmaster/scripmaster.csv",
        "https://lapi.kotaksecurities.com/scripmaster/scripmaster.csv",
        "https://gw-napi.kotaksecurities.com/scripmaster/scripmaster.csv",
    ]
    for u in urls:
        try:
            r = requests.get(u, timeout=20)
            if r.status_code != 200 or len(r.text) < 1000:
                continue
            txt = r.text
            # CSV me RELIANCE dhoondo
            reader = csv.DictReader(io.StringIO(txt))
            cols = reader.fieldnames or []
            # Column naam alag ho sakte hai - sab check karo
            sym_col = None
            tok_col = None
            seg_col = None
            for c in cols:
                cl = str(c).lower()
                if "trading" in cl and "symbol" in cl or cl in ["tradingsymbol","symbol","scrip"]:
                    sym_col = c
                if "token" in cl or cl in ["instrumenttoken","scripcode","scrip_code"]:
                    tok_col = c
                if "exchange" in cl or "segment" in cl:
                    seg_col = c
            if not sym_col or not tok_col:
                # Header alag hai - line se dhoondo
                for line in txt.splitlines()[:5]:
                    print(f"SCRIP HEADER: {line[:200]}", flush=True)
                continue
            found = 0
            for row in reader:
                try:
                    s = str(row.get(sym_col, "")).strip().upper()
                    if s in STOCK_25:
                        tok = str(row.get(tok_col, "")).strip()
                        segv = str(row.get(seg_col, "nse_cm")).strip().lower() if seg_col else "nse_cm"
                        if tok:
                            # Kotak ko nse_cm|TOKEN ya TOKEN dono try karenge
                            _stock_token_map[s] = tok
                            found += 1
                except:
                    continue
            print(f"TOKEN MAP OK: {found}/25 from {u} - {_stock_token_map}", flush=True)
            if found >= 10:
                return _stock_token_map
        except Exception as e:
            print(f"TOKEN LOAD FAIL {u}: {e}", flush=True)
            continue
    # Agar scripmaster fail ho gaya - to Neo Search se try karenge - alag se
    try:
        for sym in STOCK_25:
            try:
                # NeoAPI me search hai to use karo - nahi hai to skip
                if hasattr(client, "search"):
                    res = client.search(sym)
                    # res me token ho to le lo
                    print(f"SEARCH {sym}: {str(res)[:200]}", flush=True)
            except:
                pass
    except:
        pass
    return _stock_token_map
def _fetch_stocks_25_once():
    try:
        if not logged_in:
            return
        # Token pehli baar load hoga - uske baad cache se
        tmap = _load_token_map()
        if not tmap:
            quotes_data["STOCKS_DEBUG"] = "TOKEN MAP KHAALI HAI - Scripmaster nahi khula"
            print("STOCKS FAIL: TOKEN MAP KHAALI", flush=True)
            return
        stocks = {}
        for sym in STOCK_25:
            try:
                tok = tmap.get(sym)
                if not tok:
                    continue
                # 2 format try - nse_cm|TOKEN aur TOKEN
                q = None
                data = []
                for tk in [f"nse_cm|{tok}", str(tok), f"NSECM|{tok}"]:
                    try:
                        q = client.quotes(instrument_tokens=[{"instrument_token": tk, "exchange_segment": "nse_cm"}], quote_type="all")
                        d = q if isinstance(q, list) else (q.get("data", []) if isinstance(q, dict) else [])
                        if isinstance(d, dict): d = [d]
                        ok = False
                        for it in d:
                            if isinstance(it, dict):
                                try:
                                    if float(it.get("ltp") or it.get("last_traded_price") or 0) > 0:
                                        ok = True
                                        break
                                except:
                                    pass
                        if ok:
                            data = d
                            break
                    except:
                        continue
                if not data:
                    continue
                for item in data:
                    if not isinstance(item, dict): continue
                    raw = item.get("ltp") or item.get("last_traded_price") or item.get("lastPrice") or item.get("close") or 0
                    try: ltp = float(raw)
                    except: ltp = 0
                    if not ltp: continue
                    vol = int(get_num(item, ["volume","totalTradedVolume","tradedVolume","vol","totVol","totalVolume"]) or 0)
                    prev_close = get_num(item, ["prevClose","previousClose","close","prev_close","pClose"]) or _stock_prev_close.get(sym, ltp)
                    if prev_close: _stock_prev_close[sym] = prev_close
                    chg_pct = round((ltp - prev_close) / prev_close * 100, 2) if prev_close else 0
                    op = get_num(item, ["open","openPrice","o"]) or ltp
                    hi = get_num(item, ["high","highPrice","h"]) or ltp
                    lo = get_num(item, ["low","lowPrice","l"]) or ltp
                    stocks[sym] = {"sym": sym, "price": round(ltp, 2), "cmp": round(ltp, 2), "volume": vol, "prev_close": round(prev_close, 2), "chg_pct": chg_pct, "oi": 0, "oi_chg_pct": 0, "open": round(op, 2), "high": round(hi, 2), "low": round(lo, 2)}
                    quotes_data[f"STOCK_{sym}_PRICE"] = round(ltp, 2)
                    quotes_data[f"STOCK_{sym}_VOLUME"] = vol
                    quotes_data[f"STOCK_{sym}_OI"] = 0
                    quotes_data[f"STOCK_{sym}_CHG_PCT"] = chg_pct
                    quotes_data[f"STOCK_{sym}_PREV_CLOSE"] = round(prev_close, 2)
                    break
            except Exception as e:
                print(f"STOCK KOTAK FAIL {sym}: {e}", flush=True)
                continue
        if stocks:
            quotes_data["STOCKS"] = stocks
            quotes_data["STOCKS_COUNT"] = len(stocks)
            quotes_data["STOCKS_TIME"] = time.strftime("%H:%M:%S")
            quotes_data["STOCKS_SOURCE"] = "KOTAK-AUTO-TOKEN"
            quotes_data["STOCKS_DEBUG"] = f"KOTAK OK {len(stocks)}/25"
            print(f"STOCKS OK KOTAK: {len(stocks)}/25", flush=True)
        else:
            quotes_data["STOCKS_DEBUG"] = "KOTAK TOKEN se bhi 0 aaya"
            print(f"STOCKS FAIL KOTAK: 0/25", flush=True)
    except Exception as e:
        print(f"STOCKS LOOP FAIL - NIFTY Safe Hai: {e}", flush=True)
        return
def stocks_loop():
    while True:
        try:
            _fetch_stocks_25_once()
        except Exception as e:
            print(f"STOCKS THREAD FAIL: {e}", flush=True)
        time.sleep(10)
def fetch_fut_volume():
    fut_candidates = {
        "NIFTY": ["NIFTY31DEC26FUT","NIFTY28JAN27FUT","NIFTY26DECFUT"],
        "BANKNIFTY": ["BANKNIFTY31DEC26FUT","BANKNIFTY28JAN27FUT","BANKNIFTY26DECFUT"],
        "SENSEX": ["SENSEX31DEC26FUT","SENSEX28JAN27FUT"],
    }
    for key, segment, _ in FUT_SYMBOLS:
        found = False
        for name in fut_candidates.get(key, []):
            try:
                q = client.quotes(instrument_tokens=[{"instrument_token": name, "exchange_segment": segment}], quote_type="all")
                data = q if isinstance(q, list) else (q.get("data", []) if isinstance(q, dict) else [])
                if isinstance(data, dict): data = [data]
                for item in data:
                    if not isinstance(item, dict): continue
                    vol = get_num(item, ["volume","totalTradedVolume","tradedVolume","vol","totVol","totalVolume"])
                    if vol and vol > 0:
                        quotes_data[f"{key}_VOLUME"] = int(vol)
                        quotes_data[f"{key}_FUT_VOLUME"] = int(vol)
                        if key == "NIFTY":
                            quotes_data["VOLUME"] = int(vol)
                        print(f"FUT VOL OK {key}: {int(vol)} from {name}", flush=True)
                        found = True
                        break
                if found: break
            except:
                continue
        if not found:
            try:
                seg2 = "bse_fo" if key == "SENSEX" else "nse_fo"
                chain = client.option_chain(seg2, key)
                if isinstance(chain, dict):
                    calls = chain.get("call") or chain.get("CE") or []
                    puts = chain.get("put") or chain.get("PE") or []
                    if not calls and not puts:
                        rows = chain.get("data") or []
                        for r in rows:
                            if isinstance(r, dict):
                                if r.get("call"): calls.append(r.get("call"))
                                if r.get("put"): puts.append(r.get("put"))
                    total_vol = 0
                    for x in calls + puts:
                        if isinstance(x, dict):
                            v = get_num(x, ["volume","totalTradedVolume","tradedVolume","vol","totVol","totalVolume"])
                            total_vol += int(v) if v else 0
                    if total_vol > 0:
                        quotes_data[f"{key}_VOLUME"] = int(total_vol)
                        quotes_data[f"{key}_FUT_VOLUME"] = int(total_vol)
                        if key == "NIFTY":
                            quotes_data["VOLUME"] = int(total_vol)
                        print(f"OPT VOL OK {key}: {int(total_vol)} from Option Chain", flush=True)
                        found = True
            except Exception as e:
                print(f"OPT VOL FAIL {key}: {e}", flush=True)
        if not found:
            print(f"FUT VOL NOT FOUND {key} - Future + Option dono Fail", flush=True)
def fetch_vix():
    for key, segment, name in VIX_SYMBOLS:
        try:
            q = client.quotes(instrument_tokens=[{"instrument_token": name, "exchange_segment": segment}], quote_type="all")
            data = q if isinstance(q, list) else (q.get("data", []) if isinstance(q, dict) else [])
            if isinstance(data, dict): data = [data]
            for item in data:
                if not isinstance(item, dict): continue
                raw = item.get("ltp") or item.get("last_traded_price") or item.get("lastPrice") or item.get("close") or 0
                try: ltp = float(raw)
                except: ltp = 0
                if ltp and 5 < ltp < 60:
                    quotes_data["VIX"] = round(ltp, 2)
                    quotes_data["VIX_REAL"] = round(ltp, 2)
                    print(f"VIX OK: {ltp} from {name}", flush=True)
                    return True
        except Exception as e:
            print(f"VIX FAILED {name}:", e, flush=True)
    return False
def fetch_fii_dii():
    try:
        headers = {"User-Agent": "Mozilla/5.0", "Accept": "application/json", "Accept-Language": "en-US,en;q=0.9", "Referer": "https://www.nseindia.com/"}
        s = requests.Session()
        try:
            s.get("https://www.nseindia.com", headers=headers, timeout=10)
        except: pass
        r = s.get("https://www.nseindia.com/api/fiidiiTradeReco", headers=headers, timeout=15)
        print("FII API STATUS:", r.status_code, flush=True)
        if r.status_code != 200:
            print("FII API FAILED:", r.text[:300], flush=True)
            return
        data = r.json()
        for row in data:
            cat = str(row.get("category") or "").upper()
            try:
                net = float(row.get("netValue") or 0)
                buy = float(row.get("buyValue") or 0)
                sell = float(row.get("sellValue") or 0)
                date = row.get("date") or ""
            except:
                continue
            if "FII" in cat or "FPI" in cat:
                quotes_data["FII_NET"] = net
                quotes_data["FII_BUY"] = buy
                quotes_data["FII_SELL"] = sell
                quotes_data["FII_DATE"] = date
            elif "DII" in cat:
                quotes_data["DII_NET"] = net
                quotes_data["DII_BUY"] = buy
                quotes_data["DII_SELL"] = sell
        print(f"FII OK: FII_NET={quotes_data['FII_NET']} DII_NET={quotes_data['DII_NET']} DATE={quotes_data['FII_DATE']}", flush=True)
    except Exception as e:
        print("FII FETCH ERROR:", e, flush=True)
def fii_loop():
    fetch_fii_dii()
    while True:
        time.sleep(3600)
        fetch_fii_dii()
def fetch_loop():
    oi_counter = 0
    while True:
        try:
            try:
                fetch_prev_day_daily()
            except:
                pass
            if not logged_in:
                login()
            if logged_in:
                for key, segment, name in SYMBOLS:
                    try:
                        q = client.quotes(instrument_tokens=[{"instrument_token": name, "exchange_segment": segment}], quote_type="all")
                        data = q if isinstance(q, list) else (q.get("data", []) if isinstance(q, dict) else [])
                        if isinstance(data, dict): data = [data]
                        for item in data:
                            if not isinstance(item, dict): continue
                            raw = item.get("ltp") or item.get("last_traded_price") or item.get("lastPrice") or item.get("close") or 0
                            try: ltp = float(raw)
                            except: ltp = 0
                            if ltp:
                                quotes_data[key] = ltp
                                hist = price_history.get(key, [])
                                hist.append((time.time(), ltp))
                                hist = [x for x in hist if time.time() - x[0] < 1800]
                                price_history[key] = hist
                            op = get_num(item, ["open","openPrice","o"])
                            cl = get_num(item, ["prevClose","previousClose","close","prev_close","pClose","prev_close_price"])
                            hi = get_num(item, ["high","highPrice","h","dayHigh","day_high"])
                            lo = get_num(item, ["low","lowPrice","l","dayLow","day_low"])
                            pdh = get_num(item, ["prevHigh","previousHigh","prev_high","prevDayHigh","prev_day_high","52WeekHigh"])
                            pdl = get_num(item, ["prevLow","previousLow","prev_low","prevDayLow","prev_day_low","52WeekLow"])
                            if op:
                                quotes_data[f"{key}_OPEN"] = op
                            if cl:
                                quotes_data[f"{key}_PREV_CLOSE"] = cl
                                try:
                                    _prev_day[key]["close"] = cl
                                except: pass
                            if pdh:
                                _prev_day[key]["hi"] = pdh
                                quotes_data[f"{key}_PDH"] = pdh
                                if key == "NIFTY": quotes_data["PDH"] = pdh
                                _save_prev_day()
                            if pdl:
                                _prev_day[key]["lo"] = pdl
                                quotes_data[f"{key}_PDL"] = pdl
                                if key == "NIFTY": quotes_data["PDL"] = pdl
                                _save_prev_day()
                            if op and cl and cl != 0:
                                gap = round((op - cl) / cl * 100, 2)
                                quotes_data[f"{key}_GAP_PCT"] = gap
                            _update_day_and_prev(key, ltp, hi, lo, cl)
                    except Exception as e:
                        print(f"QUOTE FAILED {key}:", e, flush=True)
                oi_counter += 1
                if oi_counter % 3 == 1:
                    fetch_vix()
                fetch_fut_volume()
                if oi_counter % 3 == 0:
                    fetch_oi_all()
                for sym in ["NIFTY","BANKNIFTY"]:
                    t = calc_trend_15m(sym)
                    quotes_data[f"{sym}_TREND_15M"] = t
                quotes_data["TREND_15M"] = quotes_data.get("NIFTY_TREND_15M", "WAIT")
                hist_n = price_history.get("NIFTY", [])
                if hist_n:
                    quotes_data["PRICE_15M_AGO"] = hist_n[0][1]
                quotes_data["time"] = time.strftime("%H:%M:%S")
                print(f"LOOP OK 3SEC: NIFTY={quotes_data['NIFTY']} VIX={quotes_data['VIX']} VOL={quotes_data['VOLUME']} STOCKS={quotes_data.get('STOCKS_COUNT',0)} GAP={quotes_data['NIFTY_GAP_PCT']}% TREND={quotes_data['TREND_15M']} PDH={quotes_data.get('NIFTY_PDH')} PDL={quotes_data.get('NIFTY_PDL')} PREV={quotes_data.get('NIFTY_PREV_CLOSE')}", flush=True)
        except Exception as e:
            print("LOOP ERROR:", e, flush=True)
            login()
        time.sleep(3)
@app.route("/")
def home():
    return jsonify(quotes_data)
@app.route("/live_price.json")
def live_price():
    return jsonify(quotes_data)
@app.route("/status")
def status():
    return jsonify({"logged_in": logged_in, "quotes": quotes_data})
@app.route("/stocks")
def stocks_only():
    return jsonify({"STOCKS": quotes_data.get("STOCKS", {}), "STOCKS_COUNT": quotes_data.get("STOCKS_COUNT", 0), "STOCKS_TIME": quotes_data.get("STOCKS_TIME", ""), "STOCKS_DEBUG": quotes_data.get("STOCKS_DEBUG", ""), "STOCKS_SOURCE": quotes_data.get("STOCKS_SOURCE", "KOTAK-AUTO-TOKEN"), "time": quotes_data.get("time", "")})
if __name__ == "__main__":
    threading.Thread(target=fetch_loop, daemon=True).start()
    threading.Thread(target=stocks_loop, daemon=True).start()
    threading.Thread(target=fii_loop, daemon=True).start()
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
