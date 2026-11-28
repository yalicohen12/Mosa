# Universe validation harness

Tests the default-assumption rules ([default-assumptions](../models/default-assumptions.md)) for **generalisation** across a frozen 222-ticker universe, instead of tuning against a handful of large caps. The market price is only a rough sanity anchor: matching it would be circular (rules tuned until the DCF rebuilds the price), so the report counts **failure modes** and flags **sector-level** bias, not per-ticker gaps.

## Pieces
- `tests/universe/tickers.csv`: frozen universe (`ticker,note`), chosen by sector/size/awkwardness, never by valuation output. Includes cyclicals, loss-makers, negative-equity names, spin-offs, dual-class, utilities, REITs (expected unsupported), banks/insurers/brokers, recent IPOs, ADRs. Do not add or drop tickers because of what they value at; append new awkward cases only.
- `scripts/universe_report.py`: runs `routes._build` per ticker (sequential; EDGAR spacing lives in `app/data/edgar.py`, cache shared via `DATA_DIR`), records exceptions instead of failing, writes `universe-YYYY-MM-DD.csv` and `.md` here. Hand-written `## Findings` in an existing `.md` for the same date survives a rerun.
- `tests/universe/test_universe_smoke.py`: offline unit test of the summary functions; live smoke test (no crash, no NaN, bear <= base <= bull) only with `RUN_NETWORK=1`.

## Run
```
export SEC_USER_AGENT="Mosa dev dev@example.com" PYTHONPATH=. DATA_DIR=./data
python scripts/universe_report.py [--limit N] [--date YYYY-MM-DD]
RUN_NETWORK=1 pytest tests/universe
```

## Metrics (summary)
Crashes, NaN/inf, unsupported; negative base for profitable companies; `|log(base/price)| > ln 3` outliers; bear/base/bull ordering violations; base/price median and IQR per sector and per model (BIASED if median outside [0.6, 1.6], n >= 3); share of tickers with a critical data_quality flag; terminal-value share extremes (>90%, <30%).

Reports: see the dated files in this folder.

## Point-in-time backtest
The harness above checks today's values. [backtest-method.md](backtest-method.md) checks the past: it values the 2013 largest US filers at each year-end 2014–2020 with only the filings, prices and rates available then, and compares the values with the price and the next 1/3/5 years' returns versus SPY (`python -m app.jobs.backtest`). Results: `backtest-<date>.md`. Candidate default rules are compared on the same harness with `scripts/backtest_candidates.py`; see [backtest-defaults-candidates-2026-11-21.md](backtest-defaults-candidates-2026-11-21.md). Calibration of P(value > price) from these CSVs: [../research/calibration.md](../research/calibration.md) (`scripts/calibration_study.py`).

Defaults review against the backtest: [defaults-review-2026-11-21.md](defaults-review-2026-11-21.md).
