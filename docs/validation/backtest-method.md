# Point-in-time backtest: method

Answers issue #2: do the shipped default assumptions (`app/engine/defaults.py`) produce values that are (a) at a sensible level against the market and (b) informative about future returns, when they could only have used data available at the time? The [universe harness](README.md) checks today's values for failure modes; this checks the past.

Run: `python -m app.jobs.backtest` (code: `app/backtest/`, `app/jobs/backtest.py`; tests: `tests/test_backtest.py`). Results: `backtest-<date>.md` / `.csv` / `-skips.csv` in this folder.

## Design choices and why

| Choice | Decision | Reason |
|---|---|---|
| As-of dates | 31 Dec 2014 … 31 Dec 2020, yearly | Seven independent cross-sections; every date has full 1/3/5-year forward returns by end-2025. Year-end puts each company's latest 10-K roughly 2–11 months old, like a live user. |
| Fundamentals | SEC companyfacts rows with `filed` ≤ as-of, then the normal normalizer with `today = as-of` | As-reported numbers only: later restatements and later filings are invisible. Same code path as production. |
| Prices | Yahoo daily closes, split-adjusted; total return from dividend-adjusted closes | Split-adjusted closes match the normalizer's split-scaled share counts (`base_from_fundamentals` scales shares for every split after the filing). Splits are known facts, not look-ahead in value. |
| Risk-free | FRED DGS10, last observation on or before as-of | Same series as production. |
| ERP | Damodaran implied ERP, year-end value treated as published 1 Jan of the next year | Production uses the same table; the 1 Jan rule avoids using a value before it existed. |
| Beta | Weekly 5-year OLS vs SPY ending at as-of, 1%/99% clipped, Blume-adjusted | Identical to `app/data/beta.py`, cut at the as-of date. |
| Industry tables | Not used (industry beta and EV/EBITDA left empty) | Only today's Damodaran tables are on hand; using them would leak. They matter only as fallbacks: industry beta when there is no price history (never here) and EV/EBITDA for the exit-multiple method (not the default). |
| Benchmark | SPY total return over the same window | Excess return removes the market level, so the test isolates the model's cross-sectional signal. |
| Sample | Largest US filers by 2013 revenue (SEC frames), financials (SIC 6000–6799) excluded, first 200 candidates | Chosen by a rule known before the first as-of date, never by today's market cap or by valuation output. |
| Monte Carlo | Production default config, 2,000 draws, seed 42, on the base scenario | P(value > price) as the app shows it; 2,000 draws keep the run under an hour with a probability error of about ±1 pt. |

## Statistics

- **Level**: median base value / price, per date and per sector. Issue #2's rule: a median outside 0.8–1.25 calls for defaults v2. A level bias alone is not fatal if the ranking works (a constant offset can be calibrated out); a sector bias is worse, because it reorders a screener.
- **Ranking (information coefficient)**: Spearman correlation of log(value/price) with forward excess return, computed per date and averaged, with a t-statistic across the seven dates; pooled IC alongside. Quintile tables show whether the cheapest fifth by the model beat the dearest fifth.
- **Calibration**: P(value > price) against the outcome "beat SPY over the horizon". Reliability bins, Brier score, and skill against always forecasting the sample's base rate. Note this is a proxy: the model's probability is about value exceeding price, not about relative return, so a well-built model can be informative (positive skill) without being calibrated to this outcome.
- **Band**: share of names whose price three years later sits inside the bear–bull range.

## Known biases and limits

- **Survivorship**: companies are mapped to prices through SEC's *current* ticker list, so 2013 giants that were later acquired, taken private or re-registered under a new CIK (e.g. Express Scripts, the pre-2015 Google filer) drop out. The report counts them. Survivors outperformed the dropped names on average, which flatters every company's forward return equally; it biases the IC only if the dropped names were systematically cheap or dear by the model.
- **Large-cap, revenue-ranked sample**: tilted to retail, energy, autos and health care distribution; small and fast-growing companies are absent. Results do not transfer to the whole market.
- **Seven overlapping dates**: 3- and 5-year windows overlap, so the per-date ICs are not independent; read the t-statistic as indicative.
- **Restated history inside a filing**: a 10-K's comparative columns are as reported in that 10-K, which can include restatements published before as-of. That is information a user had, so it is allowed.
- **Today's code**: the backtest values the past with today's default rules and normalizer, which were written after seeing some of this period. A rule tuned on a 2025 sample can still overfit the past; changes to defaults should be judged on the IC, not only on the level.
