"""Rebuild app/backtest/market_universe.csv from a universe_report.py CSV (run with --history).

Keeps tickers the report rates reliable on the FCFF model whose value history agrees with today's value (latest history
point within 0.5x-2x of live): a history that disagrees with the live model would make the backtest trade on a wrong value.
Usage: python scripts/make_market_universe.py docs/validation/universe-YYYY-MM-DD.csv
"""
import csv
import sys

rows = list(csv.DictReader(open(sys.argv[1])))
keep = [r for r in rows if r["reliability"] == "ok" and r["status"] == "ready" and r["model"] == "fcff"
        and r["pit_over_live"] and 0.5 <= float(r["pit_over_live"]) <= 2]
with open("app/backtest/market_universe.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["ticker", "sector"])
    w.writerows((r["ticker"], r["sector"] or "Unknown") for r in sorted(keep, key=lambda r: r["ticker"]))
print(f"{len(keep)} of {len(rows)} tickers kept")
