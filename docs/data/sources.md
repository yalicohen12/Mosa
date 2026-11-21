# Data Sources and Gaps

| Need | Source | Status / gap |
|---|---|---|
| Financial statements | SEC EDGAR `companyfacts` (free, User-Agent required, ~10 req/s) | Tag inconsistency, custom tags, Q4 derived, restatements -> [tag-mapping](tag-mapping.md) |
| Segment data | EDGAR full-filing XBRL | Not in `companyfacts`. Out of v1. |
| Prices, splits, dividends, sector | yfinance (unofficial) | Can break; cache aggressively. Personal use only. |
| Analyst estimates | none reliable & free | **Biggest gap.** User supplies forecasts; defaults from history. |
| Risk-free rate | FRED 10y Treasury | OK |
| Equity risk premium, industry betas, industry multiples | Damodaran tables | Yearly manual refresh |
| Beta | Computed vs SPY from prices | OK |
| Peers | yfinance sector/industry + SIC; user-curated | Classification is rough |
| Historical multiples | Computed point-in-time | Must use filing dates to avoid look-ahead |
| Financials-specific data | EDGAR (bank taxonomy) | Phase 5 |

## Coverage verdict
Sufficient for US large/mid-cap non-financials; forecasts are user-driven by design.

## Etiquette / limits
EDGAR: identify with a User-Agent, stay under 10 req/s. Yahoo: no bulk scraping; cache.

## Damodaran CSV layout (`DATA_DIR/damodaran/`)
Generate with `python scripts/fetch_damodaran.py` (needs `pip install xlrd openpyxl`; run each January). It downloads Damodaran's tables and writes both files: ERP = implied ERP (FCFE) at year-end, industry rows = unlevered beta corrected for cash, pre-tax lease-adjusted operating margin, EV/EBITDA and trailing PE of positive-earnings firms. Jan 2026 data: ERP 4.23%, 96 industries. Not committed (`data/` is gitignored), so each checkout runs the script once.
Provenance: defaults cite `damodaran:<table>:<date>` (tables `erp`, `ev_ebitda`, `industry_beta`; date = 1 Jan of the `erp.csv` year, since the fetch script writes both files together), shown in the API `provenance` map and the UI source tooltip. Without the files the old fallbacks (4.5% ERP, 12x, beta 1.0) are named instead.
Wiring: `app/data/industry_map.py` maps the Yahoo `industry` string (explicit table, all 145 yfinance industries bar 15 with no clean Damodaran home; SIC-range fallback; else None, never guessed) to a Damodaran industry. `routes._build` then fills `MacroInputs.industry_beta` (unlevered) and `industry_ev_ebitda`, and adds an info data-quality note naming the industry used. Financials (residual-income model) are not wired. Tests read `tests/data/damodaran_industry.csv` (a copy of the CSV) and fail if a mapped name is missing.

Format: header row required; rates/margins as decimals (0.045 = 4.5%).
- `erp.csv`: `year,erp`. Last row by year wins; `year` is treated as published 1 Jan, flag `macro_stale` after 15 months.
- `industry.csv`: `industry,unlevered_beta,operating_margin,ev_ebitda,pe`. Blank cell = missing.
Missing `erp.csv` -> erp = 0.045 and flag `erp_default`.

## Company universe (SEC frames, ADR 016)
`python -m app.jobs.universe` fetches 25 XBRL frames per calendar year (annual `CY2023` durations; balance-sheet instants `CY2023Q4I`) for the last 15 complete years, about 375 requests through the shared EDGAR limiter (<= 8 req/s). Each frame holds one tag for every US filer. Rows go to `universe_fact (market, entity_id, tag, period, source, taxonomy, value, unit, currency, period_end, accession)` and `universe_entity (market, entity_id, name, location, sic)` in `cache.db`: it is rebuildable public data, not user state, so it does not belong in the user database. `universe_fetch` marks each finished frame; a rerun skips frames fetched in the last 7 days (`--force` refetches) and retries failed ones, so an interrupted run resumes. `--sic N` fills SIC codes from `submissions` for up to N companies (one request each). Code: `app/universe/` (sources per market, repository, service) and the CLI in `app/jobs/universe.py`. SEC maps each fiscal year to the calendar frame it overlaps most, so non-December year ends land in the nearest calendar year.
