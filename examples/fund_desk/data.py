"""Real daily bars for a fixed universe, cached on disk. Same free source as the terminal."""
import json, os, time, urllib.request
import pandas as pd

UNIVERSE = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "BRK-B", "JPM", "V", "UNH",
            "XOM", "JNJ", "PG", "HD", "MA", "COST", "ABBV", "MRK", "PEP", "KO",
            "AVGO", "ORCL", "CVX", "WMT", "BAC", "ADBE", "CRM", "NFLX", "AMD", "LLY"]
CACHE = os.path.join(os.path.dirname(__file__), "cache")
UA = {"User-Agent": "Mozilla/5.0 research-client"}


def bars(sym, rng="5y"):
    os.makedirs(CACHE, exist_ok=True)
    p = os.path.join(CACHE, f"{sym}_{rng}.json")
    if not os.path.exists(p) or time.time() - os.path.getmtime(p) > 86400:
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?range={rng}&interval=1d"
        raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
        open(p, "wb").write(raw)
    r = json.load(open(p))["chart"]["result"][0]
    q = r["indicators"]["quote"][0]
    df = pd.DataFrame({"open": q["open"], "high": q["high"], "low": q["low"], "close": q["close"], "volume": q["volume"]},
                      index=pd.to_datetime(r["timestamp"], unit="s").normalize())
    adj = r["indicators"].get("adjclose")
    if adj:
        f = pd.Series(adj[0]["adjclose"], index=df.index) / df["close"]
        for c in ["open", "high", "low", "close"]:
            df[c] = df[c] * f
    return df.dropna()


def panel():
    out = {}
    for s in UNIVERSE:
        out[s] = bars(s)
    return out


if __name__ == "__main__":
    P = panel()
    for s, d in P.items():
        print(s, len(d), d.index[0].date(), d.index[-1].date())
