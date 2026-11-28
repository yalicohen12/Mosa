"""Build app/backtest/preregistered_universe.csv: the largest US filers by revenue in a fixed year BEFORE the 10-year window starts.

Selection uses only that year's revenue (no reliability or value-vs-live filter), so nothing about later outcomes picks the names.
Companies from that ranking with no current ticker (acquired, delisted, re-registered) cannot be priced from today's sources and
are counted in the printout: that survivorship gap is NOT fixed, only measured.
Usage: DATA_DIR=... python scripts/make_preregistered_universe.py [--year 2015] [--top 150]
"""
import argparse
import csv
from pathlib import Path

from app.backtest.runner import sector
from app.data import edgar
from app.universe import baserates
from app.universe.repository import UniverseRepository

OUT = Path(__file__).resolve().parents[1] / "app" / "backtest" / "preregistered_universe.csv"

ap = argparse.ArgumentParser()
ap.add_argument("--year", type=int, default=2015)  # known by late 2016, i.e. before the 10-year window (starts ~Nov 2016)
ap.add_argument("--top", type=int, default=150)
a = ap.parse_args()
repo = UniverseRepository()
panel = baserates.panel(repo.facts("US", baserates.TAGS))
ranked = sorted(((e, ys[a.year]["revenue"]) for e, ys in panel.items() if a.year in ys and ys[a.year].get("revenue")), key=lambda x: -x[1])
sics, tickers = repo.sic_codes("US"), edgar.tickers_by_cik()
kept, gone = [], 0
for e, rev in ranked:
    if len(kept) + gone >= a.top:
        break
    sic = sics.get(e)
    if sic is not None and 6000 <= sic <= 6799:  # financials use another model
        continue
    t = tickers.get(int(e))
    if t is None:
        gone += 1
        continue
    kept.append((t, sector(sic), rev))
with open(OUT, "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["ticker", "sector", "revenue"])
    w.writerows(sorted(kept))
print(f"top {a.top} non-financial by FY{a.year} revenue: {len(kept)} have a current ticker, {gone} do not (not priceable, absent from the backtest)")
