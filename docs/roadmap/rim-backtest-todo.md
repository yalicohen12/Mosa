# To-do: residual-income (RIM) in the backtest

Why: the DCF shows no reliable predictive signal on the 15-year, point-in-time tests (rank IC about 0.01-0.03, t below 1.1; the 3y IC fell from 0.12 to 0.035 once the window grew from 10 to 15 years and to about 0.02 on the point-in-time S&P pool). The research literature (Frankel & Lee 1998, Penman & Sougiannis 1998) finds book-value-anchored models (residual income) rank better than finite-horizon DCF, especially at 2-3 years. We already have the residual-income engine, but only live and only for banks.

## Already in place
- `app/engine/residual_income.py`, `ri_defaults.py` (`derive_ri_assumptions`, `ri_scenarios`, `ri_value`), `app/services/ri_context.py`.
- Live valuation rates 13 banks "ok" (JPM, BAC, WFC, C, GS, MS, SCHW, COF, AXP, ...).

## The gap
`app/backtest/runner.py::evaluate` does `raise Skip(f"model {f.sector_model}")` for anything that is not FCFF, so banks get zero history points and Financial Services shows n/a in Signal quality.

## Steps
1. **Wire RI into `evaluate()`** for `sector_model == "ri"`: `ri_base_from_financials` -> `derive_ri_assumptions` (rf, ERP, beta as of date) -> `ri_scenarios` -> `ri_value` for bear/base/bull, blended 25/50/25. Same output row; cost of equity in place of WACC; FCFF-only fields empty.
2. **Sanity-check** value vs price series for the 13 banks before trusting them (never backtested). Check tangible-equity, dividend and buyback tags in 2011-2020 filings.
3. **Rebuild histories** (bump `DEFAULTS_VERSION`; invalidates every saved history). Do not do this while another history build is running.
4. **Compare on the same point-in-time list:** DCF vs RI vs both, for IC (3m-5y), quintile spread, non-overlapping IC with a bootstrap range. Run RI on *all* companies, not just banks, as the real test (literature: RI beats DCF); note RI is weak for intangible-heavy and buyback-heavy companies.
5. **Reverse DCF / implied cost of capital signal** as a second candidate (market-implied growth vs sustainable growth).
6. Insurers (9 names) and REITs (5) have no model; leave out unless 1-5 look worthwhile.

## Notes
- Bias bounds still apply: today's Damodaran betas are a mild look-ahead; survivorship is reduced by the point-in-time toggle, not removed (about 9% of member-months missing, mostly acquired names).
- Frame the result as exploratory until the model is frozen and picks are logged forward (the only out-of-sample evidence).
