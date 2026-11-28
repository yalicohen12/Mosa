"""Rebuild app/backtest/market_universe*.csv and market_universe_meta.json from a universe_report.py CSV (run with --history).

Three steps, each a hindsight filter (survivorship bias), so each is counted and written out:
 1. candidates: today's tickers in the report (the list itself is today's companies, no delisted names);
 2. 'reliable': rated ok on the FCFF model today -> market_universe_unfiltered.csv (with pit_over_live, latest history value / live value);
 3. pit_over_live within 0.5x-2x -> market_universe.csv (the original, filtered list). A name whose model value later diverged
    from its price is removed by this step after the fact.
Usage: python scripts/make_market_universe.py docs/validation/universe-YYYY-MM-DD.csv
"""
import csv
import json
import sys

rows = list(csv.DictReader(open(sys.argv[1])))
ok = sorted((r for r in rows if r["reliability"] == "ok" and r["status"] == "ready" and r["model"] == "fcff"), key=lambda r: r["ticker"])
keep = [r for r in ok if r["pit_over_live"] and 0.5 <= float(r["pit_over_live"]) <= 2]
with open("app/backtest/market_universe_unfiltered.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["ticker", "sector", "pit_over_live"])
    w.writerows((r["ticker"], r["sector"] or "Unknown", r["pit_over_live"]) for r in ok)
with open("app/backtest/market_universe.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["ticker", "sector"])
    w.writerows((r["ticker"], r["sector"] or "Unknown") for r in keep)
meta = {"report": sys.argv[1].rsplit("/", 1)[-1], "candidates": len(rows), "removed_not_reliable_fcff": len(rows) - len(ok),
        "reliable": len(ok), "removed_pit_over_live": len(ok) - len(keep), "kept": len(keep)}
json.dump(meta, open("app/backtest/market_universe_meta.json", "w"), indent=1)
print(meta)
