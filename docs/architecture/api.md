# API (FastAPI)

Thin layer: validate with pydantic, call data layer + engine, return JSON. Auto docs at `/docs`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/tickers/search?q=` | Ticker/name lookup |
| GET | `/api/companies/{ticker}` | Fundamentals, price history, data-quality flags, default assumptions, `data_version` (with `key` = `n{normalizer}:{accession}:{price date}:{risk-free date}`). Sends a weak `ETag`; `If-None-Match` gets `304` |
| POST | `/api/companies/{ticker}/valuation` | Body: `Assumptions` -> `ValuationResult`. `?reverse=false` skips the reverse DCF. `?gradient=true` (DCF only) adds `gradient` {field: dV/dx per unit of the field} for every numeric assumption in use and `curvature` {field: d2V/dx2} for terminal_growth, risk_free, wacc_override, beta and equity_risk_premium; estimate V0 + g*dx + 0.5*c*dx^2 (#70) |
| POST | `/api/companies/{ticker}/patch` | Body: `{assumptions, patch}` where `patch = {label, source, rationale?, ops: [{field, op: set\|add\|mul\|path_add\|path_set, value, years?}]}` -> `{assumptions, warnings, changes, value_before, value_after, delta, delta_pct, result}`. Values are clamped to the slider limits with a warning; a result that breaks a cross-field rule is 422 `invalid_patch`; residual-income companies 422 `patch_unsupported`. `?reverse=true` adds the reverse DCF to `result` (#98) |
| POST | `/api/companies/{ticker}/stress` | Body: `{assumptions, templates?}` (`gfc_2008`, `rates_2022`, `covid_2020`; default all) -> per template: the plan (patch, own-history or generic basis, notes, sources), stressed assumptions, value, change vs unstressed, Monte Carlo P(value > price) and p10/p50/p90. DCF companies only (422 `stress_unsupported`). See docs/models/stress.md (#108) |
| GET | `/api/companies/{ticker}/quality` | Altman Z (SIC 2000-3999) or Z'', Beneish M (8 variables) and Piotroski F for the latest fiscal year vs the prior one, plus accrual checks; every component with formula, value, weight and contribution; missing inputs listed, never zeroed. Banks and insurers 422 `unsupported`. See docs/models/quality.md (#105) |
| POST | `/api/companies/{ticker}/sensitivity` | Body: assumptions + two params/ranges -> grid |
| POST | `/api/companies/{ticker}/montecarlo` | Body: assumptions + distributions + n -> histogram, percentiles, P(value>price), tornado |
| GET | `/api/companies/{ticker}/relative` | Multiples, history, peer comparison; DCF side from the default scenarios |
| POST | `/api/companies/{ticker}/relative` | Same, with the DCF (or RI) side valued from `{assumptions, dcf_weight}` |
| POST | `/api/companies/{ticker}/refresh` | Re-check SEC and prices, rebuild, return the new company payload. 429 within 10 s of the last refresh of that ticker; 503 if upstream is down (the cached data stays) |
| GET | `/api/companies/{ticker}/events` | 8-K red/amber items and restated values, last 3 years, with EDGAR links (#102) |
| GET | `/api/system/status` | Cache and upstream rate-limiter counters |
| GET | `/api/health` | Liveness: the process is up |
| GET | `/api/ready` | Readiness: `DATA_DIR` writable and `mosa.db` migrated (required), SEC identity (advisory). `503` with per-check reasons when a required check fails; the Docker `HEALTHCHECK` uses it |
| GET | `/api/system/rates` | Treasury curve, 10y breakeven inflation and Baa spread, with series and dates (#109) |
| POST | `/api/companies/{ticker}/valuation-file` | Body: `{assumptions, montecarlo?, note?}` -> a `mosa.valuation/1` document (value recomputed on the server) |
| POST | `/api/companies/{ticker}/export.xlsx` | Body: `{assumptions}` (DCF companies) -> an .xlsx whose Inputs, Forecast and Valuation sheets are live formulas reproducing the engine, plus a Provenance sheet. 422 `unsupported_model` for residual-income companies |
| POST | `/api/valuation-file/import` | Body: a `mosa.valuation/1` document -> `{file, value_now, price_now, data_version_now, data_changed, engine_changed, ...}` |

## Valuation file: `mosa.valuation/1` (#23)
A portable valuation, saved as `<TICKER>-<date>.mosa.json`. JSON Schema: [`docs/schemas/mosa.valuation-1.schema.json`](../schemas/mosa.valuation-1.schema.json), generated from `MosaValuationFile` (`app/services/valuation_file.py`) by `scripts/export_openapi.py` and checked in CI.

| Field | Meaning |
|---|---|
| `format` | Always `"mosa.valuation/1"`. A breaking change gets a new major (`/2`); this version rejects any other value |
| `ticker`, `model` | Company and model (`dcf` or `ri`); import refuses assumptions of the other model |
| `assumptions` | Same shape as the `POST /valuation` body |
| `montecarlo` | Optional `{config, n, seed}`, enough to re-run the same simulation |
| `data` | `{version, price, price_as_of}`: the data the value was computed on (`n<normalizer>:<latest period>:<price date>`) |
| `result` | `{value_per_share, margin_of_safety}` as computed when the file was written |
| `producer` | `{app: "mosa", engine_version, assumptions_version}` |
| `note` | Optional free text, up to 2000 characters |

Values in a file are never trusted: export recomputes them, and import re-runs the assumptions on today's data and reports both. With unchanged data (`data_changed: false`) the value reproduces exactly. Unknown fields are rejected (422 naming the field), so a hand-edited file fails loudly instead of being half-read.

`data_version` on a company payload: `{normalizer, latest_filing: {form, filed, period_end, fiscal_year, fiscal_quarter} | null, fundamentals_as_of, prices_as_of}`. `latest_filing` is the newest filed 10-K/10-Q period the numbers include; `fundamentals_as_of` is when SEC was last checked.

Refresh is cheap when nothing changed: one small `submissions` request decides whether `companyfacts` must be re-downloaded (ADR 022).

Limits (#36): `{ticker}` must match `^[A-Za-z][A-Za-z0-9.\-]{0,9}$` (else 422); request bodies are capped at 64 kB (413); compute endpoints allow 20 requests/s per client with a burst of 40, and opening new companies allows a burst of 10 then one every 2 s (429 with `Retry-After`). Errors share one body: `{detail, code, message, retryable}`.

Notes
- Valuation endpoints are stateless; assumptions are sent each call (saved scenarios later, stored as JSON files or a SQLite table).
- Production: FastAPI serves the built `web/dist` as static files. Dev: Vite dev server proxies `/api` to FastAPI.
- Long fetches (first load of a ticker) return a loading status; endpoint is idempotent.

## Observability (#43)
Every response carries `X-Request-ID` (a caller-supplied ID is echoed when it is a safe token of up to 64 characters, otherwise a new one is generated) and `Server-Timing`: `app` (total), `cache` (company-data cache, `desc` = cache name and hit/stale/miss), `data` (upstream SEC, Yahoo, FRED and Treasury calls) and `engine` (valuation math), each present only when that work happened. Logs: one access line per request and one line per upstream call (source, status, ms, bytes), with the request ID; `MOSA_LOG_FORMAT=json` emits one JSON object per line. Email addresses are masked in every log record, so the SEC identity never reaches logs.

### GET /api/companies/{ticker}/value-history
Point-in-time value at each of the last ~20 quarter-ends (ADR 029): `{ticker, points:[{date, price, bear, base, bull, blended}], reason, method}`. `reason` is set (and `points` empty) when the company cannot be valued point-in-time, e.g. financials on the residual-income model. 404/503 like the other company endpoints.

### GET /api/companies/{ticker}/provenance
Why-this-number tree (ADR 030): `{ticker, root, basis, nodes:[{id, label, value, unit, formula, children:[id], source}]}`; `source` on reported leaves is `{tag, accn, form, filed, url, fy, fp, fallback, derived, note}` with `url` the EDGAR filing index. Default base scenario only. 404/503 like the other company endpoints; 422 for financials.
