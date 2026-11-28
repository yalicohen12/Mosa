"""Write app/backtest/index_members.csv (ticker, sp500, nasdaq100): S&P 500 from Wikipedia, Nasdaq-100 from Nasdaq's own list.

Today's membership only: it says which index a company is in now, not when it joined (so scoped backtests share the
survivorship bias of the universe). Re-run to refresh.
"""
import csv
import io
import json
import urllib.request

import pandas as pd

UA = {"User-Agent": "Mozilla/5.0 (index membership refresh)"}


def table(url: str, col: str, must: str) -> set[str]:
    html = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read().decode()
    for df in pd.read_html(io.StringIO(html)):
        if col in df.columns and must in df.columns:
            return {str(t).strip().upper().replace(".", "-") for t in df[col].dropna()}
    raise SystemExit(f"no table with {col!r} at {url}")


sp = table("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", "Symbol", "Security")
req = urllib.request.Request("https://api.nasdaq.com/api/quote/list-type/nasdaq100", headers={**UA, "Accept": "application/json"})
nq = {r["symbol"].strip().upper().replace(".", "-") for r in json.load(urllib.request.urlopen(req, timeout=30))["data"]["data"]["rows"]}
with open("app/backtest/index_members.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["ticker", "sp500", "nasdaq100"])
    w.writerows((t, int(t in sp), int(t in nq)) for t in sorted(sp | nq))
print(f"S&P 500: {len(sp)}, Nasdaq-100: {len(nq)}, both: {len(sp & nq)}")
