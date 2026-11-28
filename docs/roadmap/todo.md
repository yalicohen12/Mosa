# Roadmap and To-dos

> **Historical — superseded by GitHub issues (2026-11-20).** Every open item below now lives as an issue in [yalicohen12/Mosa issues](https://github.com/yalicohen12/Mosa/issues), and the forward plan is in [`../plans/`](../plans/00-master-plan.md). Do not add new items here; open an issue instead.

Legend: [ ] todo, [x] done.

## Decisions
See ADR 007–010 in [decisions](../architecture/decisions.md): share fallback, zero tax on losses, leases as debt, manual CIK overrides.

## Phase 0 – Setup
- [x] Replace Flask with FastAPI (`fastapi`, `uvicorn`, `pydantic`, `numpy`, `pandas`, `yfinance`, `httpx`, `pytest`) in `requirements.txt`
- [x] Create `app/` skeleton per [overview](../architecture/overview.md) and `web/` via `npm create vite` (React + TS)
- [x] Delete old markdown viewer and reports (`app.py`, `SOFI-analysis.md`, `company-analysis-template*.md`)
- [x] Dev scripts: run API + Vite proxy; production static serving

## Phase 1 – Data layer
- [x] Ticker -> CIK resolver
- [x] EDGAR `companyfacts` fetch + raw cache
- [x] Tag-mapping normaliser, Q4 derivation, TTM ([tag-mapping](../data/tag-mapping.md))
- [x] Validation checks and data-quality flags
- [x] yfinance prices/splits/dividends/sector with cache
- [x] FRED risk-free, Damodaran ERP/betas
- [x] Beta vs SPY
- [x] Point-in-time historical multiples (AAPL: 37 points, P/E 14–38)
- [x] Test set of ~15 tickers; coverage report (`RUN_NETWORK=1 SEC_USER_AGENT='name email' pytest tests/data/test_coverage.py`)

**Phase 1 follow-ups:** fill `Fundamentals.sector/industry` from price metadata in the service; GOOGL (dual class) in the coverage set; MSFT `Depreciation` vs cash-flow D&A check; Damodaran CSVs are not provided yet (ERP defaults to 4.5% with flag `erp_default`).

## Phase 2 – DCF engine + live UI
- [x] `dcf.py` ([model](../models/dcf-fcff.md)) with golden tests
- [x] History-based default assumptions, bear/base/bull presets
- [x] Reverse DCF solver
- [x] Sensitivity grid (WACC × g)
- [x] API endpoints: company, valuation, sensitivity
- [x] UI: search, assumption panel with sliders, forecast table, price vs value chart, heatmap (web/; `manifests/dev.sh`)
- [x] T12 manual check on AAPL, MSFT, KO, NVDA, RIVN, SNAP: no NaN/crash, sane profitable-company defaults
- [x] **Loss-maker defaults:** RIVN and SNAP default to negative value (-$38, -$8) in every scenario because the margin target stays negative; decide a rule (e.g. placeholder target margin with a loud flag) so these are usable
- [ ] Frontend gaps: ~~`growth_path` has no UI~~ (done: per-year inputs, MC shifts the path); heatmap click-to-apply only for WACC x g axes; 422 path only tested against a mocked response; JS bundle 879 kB (code-split ECharts if it matters)

## Phase 3 – Relative valuation
- [x] Point-in-time historical multiples
- [x] Peer sets (default + user-editable)
- [x] Football field + blended value
- [x] UI: Relative tab

## Phase 4 – Monte Carlo
- [x] Vectorised DCF accepting arrays
- [x] Distributions, copula correlation, constraints
- [x] Percentiles, P(value>price), tornado, breakeven view
- [x] UI: distribution editor, histogram, tornado

## Known data issues (verify before trusting)
- [ ] **Partial D&A (`da_partial`):** companies whose only D&A tag is `Depreciation` (MSFT, AVGO, ORCL, AMD) get understated D&A, so EV/EBITDA is overstated; shown as a D&A badge in the Relative tab. Evidence: AVGO `Depreciation` 0.57B vs `AmortizationOfIntangibleAssets` 8.06B (clearly partial); AMD 0.52B vs 2.3B (partial); ORCL 7.62B + 1.67B (probably partial); MSFT 34.3B vs 4.7B (probably already the full 'depreciation, amortization and other' line, so adding would double count). A blind add is unsafe; needs a per-company check or a rule validated against the cash-flow statement.
- [ ] XOM data stale (legacy CIK stopped filing); ~~AAPL long-term securities not counted as cash~~ (fixed: `long_term_securities` counted as cash-like, normalizer v7).

## Phase 5 – Financials (banks, insurers, fintechs like SOFI)
Spec: [phase-5-residual-income](../specs/phase-5-residual-income.md) (draft, minimal v1: core tags only).
- [ ] Bank-specific tag mapping (loans, deposits, NII, provisions, TCE)
- [ ] `residual_income.py` ([model](../models/residual-income.md))
- [ ] Sector routing in data layer + engine
- [ ] Financials UI inputs (ROE path, BV growth, Ke)
- [ ] Monte Carlo variables for residual income

## Backlog / maybe
- [ ] Screener
- [ ] Saved scenarios
- [ ] Segment-level data from full-filing XBRL
- [ ] REIT (FFO/AFFO) model
- [ ] Insurer-specific variant
