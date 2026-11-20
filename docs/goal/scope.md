# Scope

## In scope (v1)
- US-listed large caps and some mid caps.
- Non-financial operating companies (FCFF DCF).
- Annual + TTM fundamentals from EDGAR; prices from Yahoo.
- Scenarios (bear/base/bull), sensitivity heatmap, tornado, Monte Carlo.

## In scope (later, see roadmap)
- Financials (banks, insurers, fintechs like SOFI) via residual income. Needs sector routing and bank-specific tags.
- Screener, curated peer sets.

## Out of scope
- Small/micro caps, ADRs and foreign filers (20-F/IFRS), SPACs, pre-revenue biotech.
- REITs (FFO-based models) – show "not supported" until built.
- Real-time quotes, trading, portfolio tracking, alerts.
- Multi-user, auth, hosting.
- Segment-level forecasting (needs full-filing XBRL; revisit later).
- Paid data / analyst consensus (no reliable free source; user supplies forecasts).

## Deprecated
- The old markdown reports (`SOFI-analysis.md`, `company-analysis-template*.md`) and the Flask markdown viewer. Their section structure (reverse DCF, holding-period return, scenarios) is reference material for model design only, and the files are removed during phase 0.
