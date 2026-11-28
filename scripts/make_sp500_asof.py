"""Reconstruct point-in-time S&P 500 membership 2016-12-31 .. today from Wikipedia, by undoing the change history.

Sources: 'List of S&P 500 companies' (current table) + 'Historical components of the S&P 500' (Added/Removed/Reason).
Writes app/backtest/sp500_2016.csv (snapshot + why each name left) and app/backtest/sp500_membership.csv
(ticker, name, added, removed, left_class, left_reason: membership intervals, added <= d < removed; blank removed = still in).
`members_on(date)` reads the intervals file. Caveats: Wikipedia history is volunteer-maintained (ticker renames and
missed changes leave small gaps; effective dates can be the prior trading day); reason classes are keyword guesses.
"""
import csv
import re
import sys
import urllib.request
from datetime import date, datetime
from html.parser import HTMLParser
from pathlib import Path

UA = {"User-Agent": "Mozilla/5.0 (sp500 as-of reconstruction)"}
BASE = "https://en.wikipedia.org/wiki/"
START = date(2016, 12, 31)
OUT = Path(__file__).resolve().parent.parent / "app" / "backtest"


class Tables(HTMLParser):
    def __init__(s):
        super().__init__()
        s.t, s.r, s.c = [], None, None

    def handle_starttag(s, tag, a):
        if tag == "table": s.t.append([])
        elif tag == "tr": s.r = []
        elif tag in ("td", "th"): s.c = ""

    def handle_endtag(s, tag):
        if tag in ("td", "th") and s.c is not None: s.r.append(s.c.strip()); s.c = None
        elif tag == "tr" and s.r is not None: s.t[-1].append(s.r); s.r = None

    def handle_data(s, d):
        if s.c is not None: s.c += d


def tables(page):
    p = Tables()
    p.feed(urllib.request.urlopen(urllib.request.Request(BASE + page, headers=UA), timeout=60).read().decode())
    return p.t


ALIAS = {"FLT": "CPAY", "RE": "EG", "CDAY": "DAY"}  # tickers renamed after the change row was written


def tk(t):
    t = t.strip().upper().replace(".", "-")
    return ALIAS.get(t, t)


def classify(reason):  # ponytail: keyword guess; fine for acquired/merged, fuzzy for the rest
    r = reason.lower()
    if re.search(r"bankrupt|chapter 11", r): return "bankrupt"
    if re.search(r"acquir|acquisition|merg|buyout|taken private|take-private|combin|purchas|bought", r): return "acquired_merged"
    if re.search(r"spin|split", r): return "spun_off"
    if re.search(r"market cap|capitaliz|better represent|moved to|migrat|no longer|smaller|replac|reclass", r): return "dropped_or_moved"
    return "other"


def members_on(d, path=OUT / "sp500_membership.csv"):
    """Tickers in the S&P 500 on date d (date or ISO string), from the intervals file."""
    d = str(d)
    with open(path) as f:
        return {r["ticker"] for r in csv.DictReader(f) if r["added"] <= d and (not r["removed"] or d < r["removed"])}


def build():
    cur = next(t for t in tables("List_of_S%26P_500_companies") if t and "Symbol" in t[0])
    today = {tk(r[0]): r[1] for r in cur[1:]}
    hist = next(t for t in tables("Historical_components_of_the_S%26P_500") if t and t[0][0] == "Effective Date")
    chg = []
    for r in hist[2:]:
        if len(r) < 6: continue
        try: d = datetime.strptime(r[0], "%B %d, %Y").date()
        except ValueError: continue
        chg.append((d, tk(r[1]), r[2], tk(r[3]), r[4], r[5]))
    chg.sort(key=lambda c: c[0])
    print(f"today {len(today)} members; {len(chg)} changes, oldest {chg[0][0]}, newest {chg[-1][0]}")

    # undo changes newer than START, newest first
    mem = dict(today)
    miss = 0
    for d, a, an, rm, rn, why in reversed(chg):
        if d <= START: break
        if a:
            if a in mem: del mem[a]
            else: miss += 1
        if rm: mem[rm] = rn
    print(f"{START}: {len(mem)} members; undo-adds not found in today's list (renames?): {miss}")

    # roll forward into intervals
    rows, openi = [], {t: [t, n, str(START), "", "", ""] for t, n in mem.items()}
    for d, a, an, rm, rn, why in chg:
        if d <= START: continue
        if rm and rm in openi:
            iv = openi.pop(rm); iv[3], iv[4], iv[5] = str(d), classify(why), why; rows.append(iv)
        if a: openi[a] = [a, an, str(d), "", "", ""]
    rows += openi.values()
    drift = set(openi) ^ set(today)
    print(f"open intervals {len(openi)} vs today's list {len(today)}; symmetric diff {len(drift)}: {sorted(drift)[:20]}")
    rows.sort(key=lambda r: (r[0], r[2]))
    with open(OUT / "sp500_membership.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["ticker", "name", "added", "removed", "left_class", "left_reason"]); w.writerows(rows)
    with open(OUT / "sp500_2016.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["ticker", "name", "status", "left_date", "left_class", "left_reason"])
        for r in rows:
            if r[2] == str(START): w.writerow([r[0], r[1], "left" if r[3] else "still_member", r[3], r[4], r[5]])


def demo():
    qs = [date(y, m, d) for y in range(2016, 2027) for m, d in ((3, 31), (6, 30), (9, 30), (12, 31))]
    for q in qs:
        if date(2016, 12, 31) <= q <= date(2026, 6, 30): print(q, len(members_on(q)))


if __name__ == "__main__":
    build()
    if "--quarters" in sys.argv: demo()
