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
Hand-converted from Damodaran's tables; header row required; rates/margins as decimals (0.045 = 4.5%).
- `erp.csv`: `year,erp`. Last row by year wins; `year` is treated as published 1 Jan, flag `macro_stale` after 15 months.
- `industry.csv`: `industry,unlevered_beta,operating_margin,ev_ebitda,pe`. Blank cell = missing.
Missing `erp.csv` -> erp = 0.045 and flag `erp_default`.
