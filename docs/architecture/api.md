# API (FastAPI)

Thin layer: validate with pydantic, call data layer + engine, return JSON. Auto docs at `/docs`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/tickers/search?q=` | Ticker/name lookup |
| GET | `/api/companies/{ticker}` | Fundamentals, price history, data-quality flags, default assumptions, `data_version` |
| POST | `/api/companies/{ticker}/valuation` | Body: `Assumptions` -> `ValuationResult` |
| POST | `/api/companies/{ticker}/sensitivity` | Body: assumptions + two params/ranges -> grid |
| POST | `/api/companies/{ticker}/montecarlo` | Body: assumptions + distributions + n -> histogram, percentiles, P(value>price), tornado |
| GET | `/api/companies/{ticker}/relative` | Multiples, history, peer comparison; DCF side from the default scenarios |
| POST | `/api/companies/{ticker}/relative` | Same, with the DCF (or RI) side valued from `{assumptions, dcf_weight}` |
| POST | `/api/companies/{ticker}/refresh` | Re-check SEC and prices, rebuild, return the new company payload. 429 within 10 s of the last refresh of that ticker; 503 if upstream is down (the cached data stays) |
| GET | `/api/system/status` | Cache and upstream rate-limiter counters |

`data_version` on a company payload: `{normalizer, latest_filing: {form, filed, period_end, fiscal_year, fiscal_quarter} | null, fundamentals_as_of, prices_as_of}`. `latest_filing` is the newest filed 10-K/10-Q period the numbers include; `fundamentals_as_of` is when SEC was last checked.

Refresh is cheap when nothing changed: one small `submissions` request decides whether `companyfacts` must be re-downloaded (ADR 022).

Limits (#36): `{ticker}` must match `^[A-Za-z][A-Za-z0-9.\-]{0,9}$` (else 422); request bodies are capped at 64 kB (413); compute endpoints allow 20 requests/s per client with a burst of 40, and opening new companies allows a burst of 10 then one every 2 s (429 with `Retry-After`). Errors share one body: `{detail, code, message, retryable}`.

Notes
- Valuation endpoints are stateless; assumptions are sent each call (saved scenarios later, stored as JSON files or a SQLite table).
- Production: FastAPI serves the built `web/dist` as static files. Dev: Vite dev server proxies `/api` to FastAPI.
- Long fetches (first load of a ticker) return a loading status; endpoint is idempotent.
