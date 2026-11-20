# API (FastAPI)

Thin layer: validate with pydantic, call data layer + engine, return JSON. Auto docs at `/docs`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/tickers/search?q=` | Ticker/name lookup |
| GET | `/api/companies/{ticker}` | Fundamentals, price history, data-quality flags, default assumptions |
| POST | `/api/companies/{ticker}/valuation` | Body: `Assumptions` -> `ValuationResult` |
| POST | `/api/companies/{ticker}/sensitivity` | Body: assumptions + two params/ranges -> grid |
| POST | `/api/companies/{ticker}/montecarlo` | Body: assumptions + distributions + n -> histogram, percentiles, P(value>price), tornado |
| GET | `/api/companies/{ticker}/relative` | Multiples, history, peer comparison; DCF side from the default scenarios |
| POST | `/api/companies/{ticker}/relative` | Same, with the DCF (or RI) side valued from `{assumptions, dcf_weight}` |
| POST | `/api/companies/{ticker}/refresh` | Force data refetch |

Notes
- Valuation endpoints are stateless; assumptions are sent each call (saved scenarios later, stored as JSON files or a SQLite table).
- Production: FastAPI serves the built `web/dist` as static files. Dev: Vite dev server proxies `/api` to FastAPI.
- Long fetches (first load of a ticker) return a loading status; endpoint is idempotent.
