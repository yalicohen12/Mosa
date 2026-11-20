# Data Layer

Goal: `get_fundamentals(ticker) -> Fundamentals`, fully cached, with no source-specific quirks leaking out.

## Pipeline
1. **Resolve** ticker -> CIK (EDGAR `company_tickers.json`).
2. **Fetch** EDGAR `companyfacts` JSON (needs `User-Agent`, max ~10 req/s). Cache raw JSON on disk, normalised rows in SQLite.
3. **Normalise** (`normalize.py`): map XBRL tags to canonical fields using ordered fallbacks ([tag-mapping](../data/tag-mapping.md)); dedupe by period using latest `filed`; derive Q4 = FY − 9M YTD; compute TTM.
4. **Prices** via yfinance: daily adjusted history, splits, dividends, sector/industry. Cached, refreshed when stale.
5. **Macro**: 10y Treasury from FRED; ERP and industry betas/multiples from Damodaran tables (periodic manual refresh, stored as CSV).
6. **Derived**: beta vs SPY from price history; point-in-time historical multiples (price as of each filing date × fundamentals known at that date).

## Canonical `Fundamentals` (sketch)
Income: revenue, COGS, gross profit, EBIT, D&A, SBC, interest, tax, net income, diluted shares.
Balance: cash, debt, leases, equity, working-capital items; for financials: loans, deposits, tangible book.
Cash flow: CFO, capex, FCF.
Meta: sector_model, sic, sector/industry, fiscal year end, data-quality flags (missing tags used).

## Cache
SQLite (`data/cache.db`) + raw JSON dir. TTL: fundamentals refresh after a new 10-Q/10-K (check `filed`), prices daily.

## Failure policy
Missing critical field -> explicit data-quality flag surfaced in the UI, never a silent zero.
