# 04 - System Architecture Plan

> **Tracking issue:** [#202](https://github.com/yalicohen12/Mosa/issues/202) lists every GitHub issue from this plan. Overall sequencing: [00-master-plan.md](00-master-plan.md).

Owner: principal-engineer review, 2026-11-20. Status: proposal. Work is tracked as GitHub issues (see the issue list at the end). This file is a design reference, not a task tracker.

## TL;DR
1. The engine is in good shape: pure, vectorised and fast (0.14 ms per DCF, 36 ms per 10k-draw Monte Carlo, measured). The live-slider loop is slow only because `?reverse=true` runs about 200 scalar DCFs per request (13 ms, 99% of the request's compute). Vectorise it and add a perf budget.
2. The API layer is the weak spot. `routes._build` holds business logic, payloads are untyped `dict`s, the two caches are unbounded, have no locks, and rebuild synchronously on the hot path, and `web/src/api/types.ts` is written by hand and has already drifted (proven below). Move to Controller → Service → Repository, put `response_model` on every endpoint, and generate the TS types from OpenAPI.
3. Persistence: add a separate `mosa.db` (user state: scenarios, snapshots, watchlists, peer overrides, jobs, screener rows) next to the rebuildable `cache.db`. Use a 60-line SQL migration runner now and switch to Alembic only when Postgres arrives. Every snapshot records `data_version` and `assumptions_version`, so "why did it move" and schema changes both keep working.
4. Operations: uv with a lockfile and pinned Python, pydantic-settings, structured logs with a `Server-Timing` header, a localhost bind by default, input limits, a refresh endpoint with a cooldown, a shared EDGAR token bucket, a nightly job that checks the EDGAR `submissions` API for new filings before pulling `companyfacts`, a Dockerfile plus compose, and later a Helm chart on kind.
5. CI (GitHub Actions: ruff, mypy, pytest + hypothesis, oxlint, tsc, vitest, build, OpenAPI drift check, docker build) is P0. It is blocked first on getting `app/data` and `tests/data` back into git.

---

## Contents
- [0. Scope and limits of this review](#0-scope-and-limits-of-this-review)
- [1. Scorecard](#1-scorecard)
- [2. Current state](#2-current-state)
- [3. Findings](#3-findings)
- [4. Target architecture](#4-target-architecture)
- [5. Persistence layer](#5-persistence-layer)
- [6. Caching](#6-caching)
- [7. Refresh endpoint and background jobs](#7-refresh-endpoint-and-background-jobs)
- [8. Observability](#8-observability)
- [9. Configuration](#9-configuration)
- [10. Security](#10-security)
- [11. Dependencies and toolchain](#11-dependencies-and-toolchain)
- [12. Packaging and deployment](#12-packaging-and-deployment)
- [13. CI](#13-ci)
- [14. Testing strategy](#14-testing-strategy)
- [15. Performance budget for the live-slider loop](#15-performance-budget-for-the-live-slider-loop)
- [16. From single-user to multi-user hosted](#16-from-single-user-to-multi-user-hosted)
- [17. Phased roadmap](#17-phased-roadmap)
- [18. New ADRs to record](#18-new-adrs-to-record)
- [19. Open questions](#19-open-questions)

---

## 0. Scope and limits of this review

Read: `docs/architecture/*`, `app/**` (everything present in git), `dev.sh`, `requirements.txt`, `web/package.json`, `web/vite.config.ts`, `web/src/api/*`, `web/src/hooks.ts`, `web/src/store.ts`, `tests/*`, and the unmerged `docs/roadmap/ideas.md` on `origin/docs/ideas`.

Not inspectable: `app/data/` (EDGAR, prices, macro, beta, peers, multiples, normalize, the SQLite cache code) is missing from git. Statements about the data layer come from `docs/architecture/data-layer.md` and from how `app/api/*.py` calls it, and are marked as such. Restoring those files is the first prerequisite for CI ([13](#13-ci)).

Measured numbers: engine timings were taken on the dev box (8 cores, CPython 3.14, current numpy/pydantic/scipy). The engine was run in isolation with `app.data.*` stubbed and an AAPL-sized `BaseInputs` (revenue $400B, 15B shares, price $230). Script: `scratchpad/bench.py` (not committed).

| Call | Mean | Notes |
|---|---|---|
| `dcf.value(base, a, reverse=False)` | 0.14 ms | one vectorised `dcf_core` call plus the pydantic result |
| `dcf.value(base, a, reverse=True)` | **13.2 ms** | `reverse.solve_all`: 4 vars × (one 201-point grid + 50 scalar bisection calls) |
| `sensitivity(base, a)` 9×7 | 0.17 ms | already one batched call |
| `montecarlo.run(n=10_000)` | 36 ms | includes tornado and breakevens |
| `ValuationResult` JSON | 5.4 kB | `MCResult` JSON: 3.7 kB |

---

## 1. Scorecard

| Dimension | State | Top risk | Recommendation |
|---|---|---|---|
| Scalability | OK (single user) / At-risk (hosted) | Process-local, unbounded, lock-free caches (`routes._ctx`, `relative._cache`) rebuild synchronously on the request path. Under more than one worker or more than one user they duplicate EDGAR traffic and diverge. | A bounded single-flight cache with stale-while-revalidate ([6](#6-caching)). A shared rate limiter. Keep 1 worker until Postgres/Redis ([16](#16-from-single-user-to-multi-user-hosted)). |
| Security | At-risk | `dev.sh` binds `0.0.0.0` with no auth. No input limits on path tickers, `search?limit`, or the peers list. MC `n` goes up to 50k with no rate limit. | Bind localhost by default. Validation limits. Per-IP token bucket on compute endpoints. Optional auth mode ([10](#10-security)). |
| APIs | At-risk | Untyped `dict` payloads (`/companies`, `/relative`, `/peers`, `/health`), a hand-maintained TS mirror that has already drifted, and `api.md` out of sync with the code. | `response_model` everywhere, OpenAPI → TS codegen, a drift check in CI, runtime parsing in the client ([4.4](#44-typed-contracts)). |
| Infrastructure | Critical | No CI, no lockfile, no container, no persistence beyond the cache, no logs or metrics, and source files missing from git. | uv + lock, Docker/compose, structured logs, CI ([11](#11-dependencies-and-toolchain)-[13](#13-ci)). |
| Maintainability | OK | Engine: good (pure, golden tests). API: business logic in controllers. Engine typing is loose (`ParamArrays` fields typed `object`, untyped helpers). Key-person risk: the data layer only exists on one laptop. | C→S→R refactor ([4.2](#42-layering-controller--service--repository)), mypy (strict for new packages), hypothesis properties ([14](#14-testing-strategy)). |
| Future growth | OK | No user/tenant concept anywhere. Snapshots without data versioning cannot be explained later. | Add `user_id` columns now (default `'local'`), plus `data_version` and `assumptions_version` on every saved row ([5](#5-persistence-layer)). |

---

## 2. Current state

```mermaid
flowchart LR
  subgraph Browser
    UI[React 19 SPA<br/>zustand store, TanStack Query<br/>debounce 150 ms valuation / 300 ms sensitivity]
  end
  subgraph "uvicorn (1 process, --reload, 0.0.0.0:8000)"
    R1["api/routes.py<br/>_build(): fetch + defaults + scenarios + history<br/>_ctx: dict (unbounded, TTL 1h, no lock)"]
    R2["api/relative.py<br/>_build(): peers + multiples<br/>_cache: dict (unbounded, TTL 1h)"]
    E["engine/*<br/>pure numpy: dcf, reverse, sensitivity, montecarlo, relative, defaults"]
    D["data/* (missing from git)<br/>edgar, prices, macro, beta, peers, multiples, normalize"]
    S[StaticFiles web/dist<br/>no SPA fallback]
  end
  subgraph "DATA_DIR (./data)"
    C[(cache.db SQLite)]
    J[raw JSON]
    P[peers.json]
    DM[Damodaran CSVs - absent]
  end
  EDGAR[(SEC EDGAR<br/>10 req/s, UA required)]
  YF[(Yahoo via yfinance)]
  FRED[(FRED DGS10 CSV)]
  UI -- "JSON /api (Vite proxy in dev)" --> R1 & R2
  R2 --> R1
  R1 --> E
  R2 --> E
  R1 --> D
  R2 --> D
  D --> C & J & P & DM
  D --> EDGAR & YF & FRED
```

What works well and should be kept:
- **Engine purity** (`docs/architecture/overview.md` design rules). `dcf_core` is array-in, array-out, so Monte Carlo, sensitivity and reverse share one implementation. This is the asset that makes snapshots, attribution and the screener cheap.
- **Server-side limits** are served to the UI (`LIMITS` in `app/engine/schemas.py:11`, used by `web/src/bounds.ts`). This is a good single source of truth.
- **Error typing in the data layer** (`DataError` subclasses mapped to 404/503 in `routes._http`).

---

## 3. Findings

Each finding is tied to the scenario where it bites. Verified ones cite file:line.

### F1. Hand-maintained TS types have already drifted from the server (verified)
`web/src/api/types.ts:1` says "Hand-derived from app/engine/schemas.py". The Python `ForecastRow.discount_period / discount_factor / pv_fcff` are required `float` (`app/engine/schemas.py:96-98`), and the engine always sets them for the terminal row: `discount_period=float(N), discount_factor=(1+wacc)^-N, pv_fcff=0.0` (`app/engine/dcf.py:141-142`). The TS type declares them `number | null`, and `web/src/fixtures/valuation.json` has `null` for all three on `forecast_terminal`. Validating that fixture against `ValuationResult` fails with 3 errors (checked). So:
- Fixture mode (`VITE_USE_FIXTURES=1`) renders "–" in the Terminal column, while the real app renders a discount factor and **"PV of FCFF = 0"** for the terminal year (`web/src/components/Results.tsx:88-89`). That "0" is misleading: the terminal PV lives in `terminal.pv_tv`.
- Every future schema change can break the UI silently, because fixture mode and unit tests never touch the real schema.
Fix: generate types from OpenAPI, validate fixtures in a pytest ([14.3](#143-contract-tests)), and send `null` (or `pv_tv`) for the terminal row. Effort S.

### F2. The 1-hour cache rebuild happens synchronously inside the slider loop (verified)
`routes._get` (`app/api/routes.py:80-90`) rebuilds the context when `time.time() - c.made > CTX_TTL`. The rebuild calls fundamentals, prices, macro (FRED), beta (5 years of prices) and three DCFs. Scenario: a user leaves a DCF tab open for an hour and then moves a slider. The `POST /valuation` (150 ms debounce) and `POST /sensitivity` (300 ms) both call `_ready → _get`, both see the expired entry, and both run `_build` concurrently in the threadpool (handlers are sync `def`, and there is no lock). The slider response jumps from about 15 ms to seconds, and the upstream data layer is hit twice. The same race happens with two browser tabs on a cold ticker. Fix: single-flight per key plus stale-while-revalidate ([6](#6-caching)). Effort S-M.

### F3. Unbounded in-process caches
`_ctx: dict[str, Ctx]` (`routes.py:31`) and `_cache: dict[str, tuple[float, dict]]` (`relative.py:15`) never evict. Each `Ctx` holds about 260 weekly bars and the full payload. Each relative entry holds `px` (about 1,500 daily bars), the history series and the peer rows, so it is tens to hundreds of kB. A single user is harmless. A hosted instance hit by a crawler over `/api/companies/{ticker}` for 10k tickers grows memory without bound. Fix: a bounded LRU+TTL ([6](#6-caching)).

### F4. Business logic in controllers, untyped payloads
`routes._build` (`routes.py:39-77`) does sector routing, data-quality filtering, macro fallback (`rf, erp = 0.045, 0.045`), beta fallback, the scenario blend (`BLEND`) and history-table shaping, then returns `payload: dict`. `relative_view` (`relative.py:46-66`) blends DCF and relative output in the controller. `company`, `relative_view`, `get_peers`, `put_peers` and `health` have no `response_model`, so `/docs` and any generated client know nothing about the biggest payloads. This breaks the user's Controller → Service → Repository standard and the "no untyped data" rule. Fix: [4.2](#42-layering-controller--service--repository). Effort M.

### F5. The client trusts every response unchecked (an `any` leak)
`req<T>()` in `web/src/api/client.ts:26-34` returns `r.json()`, which is `Promise<any>` in lib.dom, as `T`. The fixtures use `as unknown as`. Any server change becomes a runtime `undefined` deep inside a chart. Fix: parse `unknown` with a schema at the boundary ([4.4](#44-typed-contracts)).

### F6. Reverse DCF dominates the live-loop cost (measured)
The UI always calls `/valuation?reverse=true` (`client.ts:63`). `solve_reverse` (`app/engine/reverse.py:62-69`) runs 50 scalar bisection steps per variable, each a full `dcf_core` call, so about 204 calls per request: 13.2 ms against 0.14 ms for the valuation itself. That is fine locally, but it is 99% of the CPU per slider tick and caps a single core at about 75 slider ticks/s, which matters once hosted. Fix: interpolate on the 201-point grid that has already been computed, then do 2-3 vectorised secant steps, solving all 4 variables in one batched call. Target under 2 ms. Effort S.

### F7. No input limits on cheap-to-call, expensive-to-serve endpoints
- `ticker: str` path params accept any string (`routes.py:113` and others). `.upper()` is the only normalisation.
- `search(limit: int = 10)` has no upper bound (`routes.py:101`).
- `PeersBody.tickers: list[str] | None` has no length or format limit (`relative.py:19`). Each peer means a fundamentals fetch, and the UI comment says "~10 s" per PUT.
- `MCRequest.n` goes up to 50,000 and `seed` is unbounded (`schemas.py:228-231`). That is about 180 ms CPU per call with no rate limit.
On a LAN-exposed `0.0.0.0` bind, anyone on the network can trigger EDGAR/Yahoo fetch storms through peer lists and burn CPU. Fix: [10](#10-security).

### F8. Production SPA deep links and static serving
`StaticFiles(directory=_dist, html=True)` (`app/main.py:23`) returns 404 for `/c/AAPL`. This was already known. It is listed here because it blocks the Docker image ([12](#12-packaging-and-deployment)).

### F9. No data versioning, so saved valuations cannot be explained later
`NORMALIZER_VERSION = 7` exists (`app/config.py:6`), but nothing records which filing a valuation was computed from. A snapshot saved without the latest accession, normaliser version, price date and macro inputs makes "why did it move?" (ideas doc A) impossible to answer. Fix: `data_version` ([5.3](#53-versioning-data-and-assumptions)).

### F10. Health check is a constant
`/api/health` returns `{"ok": true}` (`app/main.py:15-17`) even when `DATA_DIR` is unwritable or the DB is locked. A container orchestrator will keep routing to a broken pod. Fix: split liveness from readiness ([8](#8-observability)).

### F11. Engine typing has escape hatches
`ParamArrays` fields are typed `object` (`app/engine/dcf.py:15-28`). `_ratio(num, den)` and `_mean(xs)` are untyped (`app/engine/defaults.py:29-35`). Data-quality notes are `list[dict]`. These are the Python equivalent of `any`. Fix: `FloatOrArray = float | NDArray[np.float64]`, a `DataQualityNote` model, and mypy ([11](#11-dependencies-and-toolchain)).

### F12. Hosting for others carries a data-licensing risk, not just a technical one
yfinance scrapes Yahoo endpoints whose terms are aimed at personal use. EDGAR requires a declared User-Agent and fair access (10 req/s). A multi-user hosted Mosa that redistributes Yahoo-derived prices should get a terms review before it is built ([16](#16-from-single-user-to-multi-user-hosted)).

---

## 4. Target architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[React SPA<br/>generated API types + runtime parse<br/>lazy-loaded ECharts per tab]
  end
  subgraph "Mosa process (uvicorn, 1 worker; 127.0.0.1 by default)"
    MW[Middleware<br/>request id, timing + Server-Timing,<br/>auth mode, rate limit, body-size cap]
    subgraph Controllers [api/ - controllers]
      C1[companies] --- C2[valuation] --- C3[relative] --- C4[scenarios / snapshots / watchlists] --- C5[refresh / jobs / system]
    end
    subgraph Services [services/]
      S1[CompanyContextService] --- S2[ValuationService] --- S3[RelativeService] --- S4[SnapshotService + Attribution] --- S5[RefreshService] --- S6[JobService + Scheduler]
    end
    subgraph Repos [repositories/]
      R1[FundamentalsRepo / PriceRepo / MacroRepo] --- R2[ScenarioRepo / SnapshotRepo / WatchlistRepo / PeerOverrideRepo / JobRepo / ScreenerRepo]
    end
    ENG[engine/ - pure, unchanged API]
    GW["data/ gateways<br/>EdgarClient, YahooClient, FredClient<br/>shared TokenBucket(8 rps)"]
    CACHE[core/cache.py<br/>LRU+TTL, single-flight, SWR]
  end
  subgraph Storage [DATA_DIR volume]
    CDB[(cache.db - rebuildable)]
    MDB[(mosa.db - user state, migrated, backed up)]
  end
  UI --> MW --> Controllers --> Services
  Services --> ENG
  Services --> CACHE
  Services --> Repos
  R1 --> GW --> EXT[(EDGAR / Yahoo / FRED)]
  R1 --> CDB
  R2 --> MDB
```

### 4.1 Module layout

```
app/
  main.py                 create_app(settings) -> FastAPI; lifespan builds Container, runs migrations, starts scheduler
  core/
    settings.py           pydantic-settings Settings (section 9)
    logging.py            JSON/console logging, request-id contextvar
    middleware.py         RequestId, Timing (Server-Timing), BodySizeLimit
    ratelimit.py          TokenBucket (in-process; Redis-backed later)
    cache.py              TTLCache[K, V] with single-flight + stale-while-revalidate
    db.py                 sqlite3 connection factory (WAL, foreign_keys=ON), migration runner
    container.py          @dataclass Container: settings, repos, services (wired once in lifespan)
  api/                    CONTROLLERS: routers only. Parse -> call service -> map errors. No numpy, no data/ imports.
    deps.py               get_container(), get_user() (auth mode), rate-limit dependencies
    schemas.py            API-only response models: CompanyView, RelativeView, PeersView, SnapshotOut, ...
    errors.py             DomainError -> HTTPException mapping (replaces routes._http)
    companies.py valuation.py relative.py peers.py scenarios.py snapshots.py watchlists.py refresh.py system.py
  services/               SERVICES: orchestration and business rules; return pydantic models
    company_context.py    (moved from routes._build) -> CompanyContext(base, view)
    valuation.py relative.py peers.py snapshots.py attribution.py refresh.py jobs.py screener.py
  repositories/           REPOSITORIES: the only code that touches SQLite or the data layer
    fundamentals.py       wraps data.service/prices/macro/beta/multiples behind a Protocol
    scenarios.py snapshots.py watchlists.py peer_overrides.py jobs.py screener.py
  engine/                 unchanged (pure); schemas.py keeps the engine models
  data/                   gateways and normaliser (restored from the collaborator); gain the shared TokenBucket
  db/migrations/          0001_init.sql, 0002_..., applied by core/db.py
  jobs/__main__.py        `python -m app.jobs refresh --scope watchlist|screener|ticker:AAPL`
```

### 4.2 Layering: Controller → Service → Repository

Rules (enforced by an import-linter contract in CI, `importlinter` "layers" type):
- `api` may import `services`, `api.schemas`, `core`. It must not import `data`, `repositories` or `numpy`.
- `services` may import `engine`, `repositories` (via Protocols), `core`. It must not import `fastapi`.
- `repositories` may import `data`, `core.db`. It must not import `services` or `api`.
- `engine` imports only numpy/scipy/pydantic plus `app.data.models` (today `engine/inputs.py`, `engine/defaults.py`). Later, `Fundamentals` should move to a `domain/` package so the engine does not import from `data/` at all.

Controller example (replaces `routes.company` and `routes._get`):

```python
# app/api/companies.py
router = APIRouter(prefix="/api/companies", tags=["companies"])
Ticker = Annotated[str, Path(pattern=r"^[A-Za-z][A-Za-z0-9.\-]{0,9}$")]

@router.get("/{ticker}", response_model=CompanyView)
def get_company(ticker: Ticker, svc: CompanyContextService = Depends(company_context_service)) -> CompanyView:
    return svc.get(ticker.upper()).view          # DomainError -> HTTP via api/errors.py exception handler
```

Service example (the logic of `routes._build`, now typed):

```python
# app/services/company_context.py
@dataclass(frozen=True)
class CompanyContext:
    base: BaseInputs
    view: CompanyView            # discriminated union: ReadyCompany | UnsupportedCompany
    data_version: str

class CompanyContextService:
    def __init__(self, repo: FundamentalsRepository, cache: TTLCache[str, CompanyContext], settings: Settings) -> None: ...
    def get(self, ticker: str) -> CompanyContext:
        return self._cache.get_or_load(ticker, lambda: self._build(ticker))
    def invalidate(self, ticker: str) -> None: ...
```

Typed views (replacing `payload: dict`):

```python
class DataQualityNote(BaseModel):
    field: str
    severity: Literal["info", "warn", "critical"]
    msg: str

class HistoryRow(BaseModel):
    label: str
    revenue: float | None; ebit_margin: float | None; fcf: float | None; capex_pct: float | None; da_pct: float | None

class ScenarioValues(BaseModel):
    bear: float; base: float; bull: float; blended: float

class ReadyCompany(BaseModel):
    status: Literal["ready"] = "ready"
    ticker: str; name: str; sector: str | None; industry: str | None
    sector_model: Literal["fcff"]; as_of: date; price: float
    price_history: list[tuple[date, float]]
    history: list[HistoryRow]
    data_quality: list[DataQualityNote]
    default_assumptions: ScenarioSet
    default_provenance: dict[str, str]
    scenario_values: ScenarioValues
    limits: dict[str, tuple[float, float]]
    min_wacc_spread: float
    data_version: str                                   # new, see 5.3

class UnsupportedCompany(BaseModel):
    status: Literal["unsupported"] = "unsupported"
    ticker: str; name: str; sector_model: Literal["residual_income", "unsupported"]; reason: str
    as_of: date; price: float | None

CompanyView = Annotated[ReadyCompany | UnsupportedCompany, Field(discriminator="status")]
```

The same treatment applies to `RelativeView` (today the `dict` built at `relative.py:40-43,66`), `PeersView`, `PeersPutResult` and `Health`.

### 4.3 Dependency injection
One `Container` dataclass is built in `lifespan` and stored on `app.state.container`. `api/deps.py` exposes `Depends` functions. Tests build a container with fake repositories instead of monkeypatching module globals as `tests/test_api.py:15-23` does today. That pattern breaks as soon as code moves out of `routes`.

### 4.4 Typed contracts
1. Every endpoint gets a `response_model`. `scripts/export_openapi.py` writes `web/openapi.json` (committed).
2. `npx openapi-typescript web/openapi.json -o web/src/api/schema.gen.ts`. `types.ts` becomes thin aliases (`export type ValuationResult = components['schemas']['ValuationResult']`), so existing imports keep working.
3. Runtime parse at the boundary. Generate zod schemas from the same `openapi.json` (for example orval's zod output; pick one generator and pin it), then change `req` to:

```ts
async function req<S extends z.ZodType>(schema: S, path: string, init?: RequestInit): Promise<z.infer<S>> {
  const r = await fetch(path, init)
  const body: unknown = await r.json().catch(() => null)
  if (!r.ok) throw new ApiError(r.status, extractDetail(body, r.statusText))
  return schema.parse(body)
}
```
Parse cost is negligible (5 kB payloads). On failure, log once and show an error state instead of rendering `undefined`.
4. The CI drift check regenerates both files and runs `git diff --exit-code`.

Do not version the API path yet (`/api/v1`). There is one first-party client, and codegen turns breaking changes into compile errors. Add `/api/v1` only when a third-party client exists ([16](#16-from-single-user-to-multi-user-hosted)).

---

## 5. Persistence layer

### 5.1 Two databases, on purpose
| File | Contents | Rebuildable? | Backup | Migrations |
|---|---|---|---|---|
| `DATA_DIR/cache.db` (exists, data layer) | raw/normalised fundamentals, prices | yes: delete it and it refetches | no | the data layer's own `NORMALIZER_VERSION` invalidation |
| `DATA_DIR/mosa.db` (new) | scenarios, snapshots, watchlists, peer overrides, jobs, screener rows | **no** (user work) | yes (nightly `.backup`; Litestream when hosted) | `app/db/migrations/*.sql` |

Separate files mean "clear the cache" can never delete a user's work, each file gets its own backup policy, and the user DB stays small (MBs).

### 5.2 Schema (0001_init.sql)

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE schema_migrations (
  version     INTEGER PRIMARY KEY,
  name        TEXT NOT NULL,
  checksum    TEXT NOT NULL,           -- sha256 of the file; runner refuses edited, already-applied migrations
  applied_at  TEXT NOT NULL            -- ISO-8601 UTC
);

CREATE TABLE scenarios (                -- named, editable assumption sets ("my bull case")
  id                   TEXT PRIMARY KEY,              -- ULID
  user_id              TEXT NOT NULL DEFAULT 'local',
  ticker               TEXT NOT NULL,
  name                 TEXT NOT NULL CHECK (length(name) BETWEEN 1 AND 80),
  assumptions_json     TEXT NOT NULL CHECK (json_valid(assumptions_json)),
  assumptions_version  INTEGER NOT NULL,              -- see 5.3
  created_at           TEXT NOT NULL,
  updated_at           TEXT NOT NULL,
  UNIQUE (user_id, ticker, name)
);

CREATE TABLE snapshots (                -- immutable record of "what I thought on date X"
  id                   TEXT PRIMARY KEY,
  user_id              TEXT NOT NULL DEFAULT 'local',
  ticker               TEXT NOT NULL,
  scenario_id          TEXT REFERENCES scenarios(id) ON DELETE SET NULL,
  kind                 TEXT NOT NULL CHECK (kind IN ('manual','auto')),   -- auto = nightly watchlist job
  label                TEXT,
  note                 TEXT,
  assumptions_json     TEXT NOT NULL CHECK (json_valid(assumptions_json)),
  assumptions_version  INTEGER NOT NULL,
  data_version         TEXT NOT NULL,                 -- see 5.3
  engine_version       TEXT NOT NULL,                 -- app version / git sha
  price                REAL,
  price_as_of          TEXT,
  value_per_share      REAL NOT NULL,
  value_bear           REAL, value_base REAL, value_bull REAL,
  mc_p50               REAL, mc_p_above_price REAL,   -- nullable: only when MC was run
  inputs_digest_json   TEXT NOT NULL CHECK (json_valid(inputs_digest_json)),  -- BaseInputs + macro (rf, erp, beta) for attribution
  created_at           TEXT NOT NULL
);
CREATE INDEX ix_snapshots_user_ticker_time ON snapshots(user_id, ticker, created_at DESC);

CREATE TABLE watchlists (
  id         TEXT PRIMARY KEY,
  user_id    TEXT NOT NULL DEFAULT 'local',
  name       TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE (user_id, name)
);
CREATE TABLE watchlist_items (
  watchlist_id  TEXT NOT NULL REFERENCES watchlists(id) ON DELETE CASCADE,
  ticker        TEXT NOT NULL,
  scenario_id   TEXT REFERENCES scenarios(id) ON DELETE SET NULL,  -- value with my scenario, else defaults
  target_mos    REAL,                                              -- alert threshold, e.g. 0.25
  position      INTEGER NOT NULL DEFAULT 0,
  added_at      TEXT NOT NULL,
  PRIMARY KEY (watchlist_id, ticker)
);

CREATE TABLE peer_overrides (           -- replaces DATA_DIR/peers.json (imported once by 0002)
  user_id    TEXT NOT NULL DEFAULT 'local',
  ticker     TEXT NOT NULL,
  peers_json TEXT NOT NULL CHECK (json_valid(peers_json)),
  updated_at TEXT NOT NULL,
  PRIMARY KEY (user_id, ticker)
);

CREATE TABLE valuation_rows (           -- nightly computed defaults: feeds watchlist + screener (global, not per user)
  ticker            TEXT PRIMARY KEY,
  computed_at       TEXT NOT NULL,
  data_version      TEXT NOT NULL,
  status            TEXT NOT NULL CHECK (status IN ('ready','unsupported','error')),
  error_code        TEXT,
  price             REAL, market_cap REAL,
  value_bear REAL, value_base REAL, value_bull REAL, value_blended REAL,
  margin_of_safety  REAL,
  mc_p_above_price  REAL, mc_p25 REAL, mc_p50 REAL, mc_p75 REAL,
  implied_growth    REAL,                -- reverse DCF on base
  roic REAL, ev_ebitda REAL, pe REAL,
  sector TEXT, industry TEXT,
  dq_critical_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX ix_valuation_rows_mos ON valuation_rows(margin_of_safety);

CREATE TABLE jobs (
  id           TEXT PRIMARY KEY,
  kind         TEXT NOT NULL,             -- refresh_watchlist | refresh_screener | refresh_ticker | backup
  scope_json   TEXT NOT NULL CHECK (json_valid(scope_json)),
  status       TEXT NOT NULL CHECK (status IN ('queued','running','succeeded','failed','cancelled')),
  lease_until  TEXT,                      -- running job heartbeat; a stale lease means it is reclaimable
  started_at   TEXT, finished_at TEXT,
  stats_json   TEXT CHECK (stats_json IS NULL OR json_valid(stats_json)),  -- {tickers, fetched, unchanged, failed, edgar_requests}
  error        TEXT,
  created_at   TEXT NOT NULL
);
CREATE INDEX ix_jobs_kind_status ON jobs(kind, status);
```

Design notes:
- Every user-owned table has `user_id TEXT NOT NULL DEFAULT 'local'`. Single-user mode never sets it, and multi-user mode needs no table rewrite.
- `valuation_rows` is global. Fundamentals are the same for everyone, so the nightly job runs once per ticker, not once per user.
- JSON columns hold pydantic-serialised models and are re-validated on read by the repository (`Assumptions.model_validate_json`), so nothing untyped leaves a repository.
- Connection setup: `journal_mode=WAL`, `synchronous=NORMAL`, `foreign_keys=ON`, `busy_timeout=5000`. With one process and short transactions there is no contention.

### 5.3 Versioning data and assumptions
- `data_version = f"n{NORMALIZER_VERSION}:{latest_accession}:{price_date}:{rf_date}"`, built by `FundamentalsRepository`. The latest accession comes from the filings the data layer already reads (EDGAR `filed`/accession). It goes into `CompanyView.data_version`, every snapshot and every `valuation_rows` row, and it is the cache key suffix ([6](#6-caching)).
- `assumptions_version` is an integer constant next to `Assumptions` (start at 1; `growth_path` already shows the model changes). `app/engine/assumption_upgrades.py` holds `UPGRADES: dict[int, Callable[[dict[str, JsonValue]], dict[str, JsonValue]]]`. The repository applies upgrades in order before `model_validate`. A golden test loads one stored JSON per historical version.

### 5.4 Migration runner (and why not Alembic yet)
Alembic needs SQLAlchemy models or Core metadata, and its SQLite support needs batch mode for most `ALTER`s. That is real weight for 7 tables in a single-file DB. The runner in `app/core/db.py` is about 60 lines:
1. `CREATE TABLE IF NOT EXISTS schema_migrations`.
2. List `app/db/migrations/NNNN_name.sql` and compare checksums of applied ones (fail loudly on mismatch).
3. Apply each pending file in a single transaction (`BEGIN IMMEDIATE ... COMMIT`) and insert the row.
4. Run from `lifespan` at startup and from `python -m app.db migrate`. Take a `.backup` to `mosa.db.pre-NNNN` before applying.

Repositories hold the SQL (parameterised, ANSI-leaning, using `ON CONFLICT ... DO UPDATE`, which Postgres shares). **Trigger to switch:** when Postgres is introduced (stage 3 in [16](#16-from-single-user-to-multi-user-hosted)), port the schema to SQLAlchemy Core + Alembic, starting from a baseline revision equal to the latest SQL migration. Record this as ADR 018.

### 5.5 Persistence API (shapes)

| Method | Path | Body → Response |
|---|---|---|
| GET | `/api/companies/{t}/scenarios` | → `ScenarioOut[]` |
| POST | `/api/companies/{t}/scenarios` | `{name, assumptions}` → `ScenarioOut` (409 on duplicate name) |
| PUT / DELETE | `/api/scenarios/{id}` | `{name?, assumptions?}` → `ScenarioOut` / 204 |
| GET | `/api/companies/{t}/snapshots?limit=50` | → `SnapshotOut[]` (time series for the value-vs-price chart) |
| POST | `/api/companies/{t}/snapshots` | `{assumptions, label?, note?, scenario_id?, include_mc?: bool}`. The server recomputes the value; the client never sends values. → `SnapshotOut` |
| GET | `/api/snapshots/{id}/attribution` | → `{from, to, steps: [{group: 'financials'|'macro'|'shares'|'assumptions', delta_per_share}], price_delta}` |
| GET / POST | `/api/watchlists` | → `WatchlistOut[]` / `{name}` |
| GET | `/api/watchlists/{id}` | → `{id, name, rows: WatchlistRow[]}` (joined with `valuation_rows`; `stale: bool` if `computed_at` is older than 36 h) |
| PUT | `/api/watchlists/{id}/items` | `{items: [{ticker, scenario_id?, target_mos?}]}` (max 200) |
| GET | `/api/screener?mos_min=&sector=&p_above_min=&sort=&limit=` | → `ScreenerRow[]` (pure SQL over `valuation_rows`) |

The product plans own what these features look like. This table fixes the backend contract they build on.

---

## 6. Caching

Layers, from hot to cold:

| Layer | What | Key | Bound | TTL / invalidation |
|---|---|---|---|---|
| L1 in-process | `CompanyContext` (BaseInputs + view) | `ticker` | LRU 128 entries | soft TTL 1 h (serve stale, refresh in background), hard TTL 24 h; dropped on refresh or when `data_version` changes |
| L1 in-process | `RelativeContext` | `(ticker, peers_hash)` | LRU 64 | same as above; PUT peers changes `peers_hash`, so there is no manual pop |
| L1 in-process | ticker list for search | singleton | 1 | 24 h |
| L2 SQLite | `cache.db` (data layer) | as today | disk | fundamentals: new filing; prices: daily |
| L2 SQLite | `valuation_rows` | ticker | universe size | nightly job |
| HTTP | `Cache-Control: private, max-age=60` on GET company/relative; `ETag = data_version` | | | browser revalidates cheaply |

`core/cache.py` (about 80 lines, no new dependency; `cachetools.TLRUCache` is fine too, but single-flight needs its own lock anyway):

```python
class TTLCache(Generic[K, V]):
    def __init__(self, maxsize: int, soft_ttl: float, hard_ttl: float, executor: Executor) -> None: ...
    def get_or_load(self, key: K, load: Callable[[], V]) -> V:
        """Fresh hit -> return. Soft-expired -> return stale, schedule one background reload.
        Miss/hard-expired -> one thread loads under a per-key lock; concurrent callers wait on it."""
    def invalidate(self, key: K) -> None: ...
    def stats(self) -> CacheStats: ...   # hits, misses, stale_served, loads, load_ms_p95 -> /api/system/status
```

This fixes F2 (no synchronous rebuild in the slider loop, no duplicate build) and F3 (bounded). Note the semantics change: after the soft TTL the user sees a context up to one load-time old. That is acceptable because prices update once a day in this data model.

Engine results are not cached: 0.14 ms is cheaper than hashing a request. Monte Carlo results could be cached on `(data_version, assumptions_hash, config_hash, n, seed)` because they are deterministic per seed, but at 36 ms only the snapshot path needs it. Skip that for now.

---

## 7. Refresh endpoint and background jobs

### 7.1 Shared EDGAR rate limiter
EDGAR fair access allows 10 req/s per IP with a declared User-Agent. Add `core/ratelimit.TokenBucket(rate=settings.edgar_rps (default 8), burst=8)`, one instance per process, used by `data/edgar.py` for every request (companyfacts, submissions, ticker list). Yahoo gets its own bucket (default 2 rps, plus exponential backoff with jitter on 429; yfinance is the fragile part). Log every upstream call with `source, url_kind, status, ms, bytes, cache_hit` ([8](#8-observability)). With multiple processes the bucket moves to Redis ([16](#16-from-single-user-to-multi-user-hosted)).

### 7.2 Change detection before fetching
`companyfacts` is large (several MB for big filers). The EDGAR `submissions/CIK##########.json` endpoint is small and lists recent accessions. The refresh logic per ticker:

```
latest = edgar.latest_accession(cik)              # 1 small request
if latest == stored.latest_accession and not force: fundamentals unchanged
else: fetch companyfacts, normalise, store; data_version changes
prices: one Yahoo history call (or batched yf.download for many tickers)
```
In a typical night only a small share of tickers file anything, so most companyfacts downloads are skipped. For a screener universe of about 900 tickers (S&P 500 + MidCap 400): 900 submissions calls at 8 rps take about 2 minutes. If the universe grows past a few thousand, use EDGAR's nightly bulk `companyfacts.zip` instead of per-ticker calls (research item).

### 7.3 `POST /api/companies/{ticker}/refresh`
This is documented in `api.md` but missing in code.

```
POST /api/companies/AAPL/refresh?force=false
200 {
  "ticker": "AAPL",
  "fundamentals": "unchanged" | "updated",
  "prices": "updated",
  "data_version": "n7:0000320193-26-000123:2026-11-19:2026-11-19",
  "latest_filing": {"form": "10-K", "filed": "2026-10-31", "accession": "0000320193-26-000123"},
  "took_ms": 1840
}
429 {"detail": "refreshed 12 s ago"}  + Retry-After: 48     # per-ticker cooldown 60 s
```
It runs synchronously because a single ticker is a few seconds at most, and the UI shows a spinner on the button. Then `CompanyContextService.invalidate(ticker)` and `RelativeService.invalidate(ticker)` run, and the client invalidates the `['company', t]` and `['relative', t]` queries. The UI shows `data_version` and "as of" in the header.

### 7.4 Jobs

```mermaid
sequenceDiagram
  participant Sched as Scheduler (in-process, optional)
  participant CLI as python -m app.jobs
  participant API as POST /api/jobs/refresh
  participant JS as JobService
  participant DB as mosa.db jobs
  participant RS as RefreshService
  participant ED as EDGAR (8 rps bucket)
  Sched->>JS: 02:30 America/New_York refresh_watchlist, Sun 03:00 refresh_screener
  CLI->>JS: same entrypoint (cron / systemd timer / k8s)
  API->>JS: manual trigger (admin)
  JS->>DB: claim job (INSERT running, lease_until=now+5m) unless one is running
  loop each ticker (bounded concurrency 4)
    JS->>RS: refresh(ticker)
    RS->>ED: submissions -> companyfacts if changed
    RS-->>JS: data_version
    JS->>DB: compute defaults (+MC 2k draws) -> UPSERT valuation_rows, auto snapshot for watchlist tickers, heartbeat lease
  end
  JS->>DB: status=succeeded, stats_json
```

- **One entrypoint, three triggers:** `app/jobs/__main__.py`, the in-process scheduler (APScheduler `BackgroundScheduler` with a cron trigger, on when `MOSA_SCHEDULER=1`, which is the default in the Docker image), and `POST /api/jobs/refresh {scope}` (admin only when auth is on).
- **No overlap:** the claim is a single `INSERT ... WHERE NOT EXISTS (running job of kind with lease_until > now)`. A crashed run's lease expires and the next run takes over.
- **Per-ticker isolation:** one bad ticker writes `valuation_rows.status='error', error_code` and the job continues. Stats record counts.
- **Nightly MC** uses n=2,000 (P(value>price) has a standard error of about 1 pt at that n) to keep a 900-ticker run around 900 × (75 ms compute + fetch) ≈ a few minutes of CPU.
- **Status:** `GET /api/jobs?kind=&limit=` and `GET /api/jobs/{id}`. The watchlist UI shows "updated 6 h ago" and a failure badge from these.

---

## 8. Observability

- **Logging:** stdlib `logging` with a JSON formatter (`LOG_FORMAT=json|console`, console in dev). Each line carries `ts, level, logger, msg, request_id, route, ticker, ms`. Add a `RequestId` middleware (accept `X-Request-ID` or generate one; echo it back). Never log `SEC_USER_AGENT` (it holds an email address) or auth headers. Upstream calls log one line each (7.1). Jobs log start/finish with stats.
- **Timing:** middleware adds `Server-Timing: app;dur=12.4, engine;dur=0.9, data;dur=0.0, cache;desc="hit"` so the browser's devtools Network panel shows the server breakdown for every slider request with no extra tooling. Services record spans with a tiny `timed("engine")` context manager that writes to a contextvar.
- **Health:** `GET /api/health` is liveness (process up, constant). `GET /api/ready` is readiness: `mosa.db` opens and migrations are current, `DATA_DIR` is writable, the ticker list is loaded. It returns 503 with reasons. `GET /api/system/status` returns versions (app, normaliser, assumptions, schema), cache stats, last job per kind, and EDGAR bucket usage, for a small "System" panel and for debugging.
- **Metrics:** Prometheus `/metrics` (`prometheus-client`) only at the Kubernetes stage: request duration histogram by route, upstream calls by source/status, cache hit ratio, job duration, valuation_rows freshness. Not needed before then.
- **Frontend:** `performance.mark/measure` around slider input → render of the result card, reported to the console in dev and to `POST /api/telemetry` only if a hosted instance opts in. This is how the budget in [15](#15-performance-budget-for-the-live-slider-loop) is checked end to end.

---

## 9. Configuration

Replace module globals in `app/config.py` with `pydantic-settings`:

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MOSA_", env_file=".env", extra="forbid")
    sec_user_agent: str = Field(validation_alias=AliasChoices("SEC_USER_AGENT", "MOSA_SEC_USER_AGENT"),
                                pattern=r".+@.+")                    # EDGAR wants a name + email
    data_dir: Path = Field(default=Path("data"), validation_alias=AliasChoices("DATA_DIR", "MOSA_DATA_DIR"))
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: Literal["DEBUG", "INFO", "WARNING"] = "INFO"
    log_format: Literal["json", "console"] = "console"
    auth_mode: Literal["none", "token", "proxy"] = "none"
    api_token: SecretStr | None = None                 # required when auth_mode == "token"
    proxy_user_header: str = "X-Forwarded-User"        # trusted only when auth_mode == "proxy"
    cors_origins: list[str] = []
    edgar_rps: float = Field(default=8.0, gt=0, le=10)
    yahoo_rps: float = Field(default=2.0, gt=0, le=5)
    scheduler: bool = False
    refresh_cron: str = "30 2 * * *"
    screener_cron: str = "0 3 * * 0"
    mc_max_n: int = Field(default=50_000, ge=500, le=50_000)   # lower (e.g. 20_000) when hosted
    ctx_cache_size: int = 128
    @model_validator(mode="after")
    def _auth(self) -> Self: ...                       # token mode needs api_token; host != 127.0.0.1 with auth none -> warning log
```

`get_settings()` is `lru_cache`d and injected via `Depends`. Tests override it, which replaces the `monkeypatch.setattr(config, "DATA_DIR", ...)` in `tests/conftest.py:6`. Keep the unprefixed `SEC_USER_AGENT` and `DATA_DIR` aliases so the README and `dev.sh` keep working. `FRED_API_KEY` is unused (README says so) and should be removed. Add `.env.example`.

---

## 10. Security

Proportional to the stages in [16](#16-from-single-user-to-multi-user-hosted).

**Stage 0 (local, now), all P0/P1 and size S:**
- `dev.sh`: `--host "${HOST:-127.0.0.1}"` for both uvicorn and Vite. LAN exposure becomes an explicit `HOST=0.0.0.0`, and the server logs a warning if `auth_mode=none` with a non-loopback host.
- Input validation (F7): a `Ticker` path type with regex `^[A-Za-z][A-Za-z0-9.\-]{0,9}$` used on every route. `search` gets `q: max_length=40`, `limit: Field(10, ge=1, le=50)`. `PeersBody.tickers: list[Ticker] | None` with `max_length=15`. `MCRequest.n` capped by `settings.mc_max_n` (default 50k locally, which matches the UI's Draws input max at `web/src/components/MonteCarlo.tsx:243`; set 20k when hosted). Serve the cap in `limits` so the input's `max` follows the server. `seed` gets `ge=0, le=2**32-1`. A body-size middleware caps requests at 64 kB (the largest legitimate body, MC config, is about 3 kB).
- Rate limiting: an in-process token bucket per client IP (or per user in auth modes) as a FastAPI dependency. Compute endpoints (`valuation`, `sensitivity`, `montecarlo`) get 20 rps with burst 40. That is generous for slider use: one tick is 2 requests and debounce bounds it. Fetch-triggering endpoints (`PUT peers`, `refresh`, company on a cold miss) get 1 per 10 s per ticker. 429 responses carry `Retry-After`. No new dependency is needed (slowapi is an option, but its decorator style fights the dependency-injection layering).
- Security headers on static responses: `Content-Security-Policy: default-src 'self'; style-src 'self' 'unsafe-inline'` (ECharts sets inline styles), `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `frame-ancestors 'none'`.
- Dependency scanning in CI: `pip-audit` (via `uv export`), `npm audit --omit=dev --audit-level=high`, and Dependabot for pip/npm/actions.
- Secrets: `.env` is already gitignored. `api_token` is `SecretStr`. CI uses repo secrets only for the network-test job.

**Stage 1 (hosted for yourself):** `auth_mode=token` (bearer token checked in a dependency; the SPA stores it in `sessionStorage` after a one-field login page) or, preferably, `auth_mode=proxy` behind Tailscale / Cloudflare Access / oauth2-proxy, trusting `X-Forwarded-User` only from the proxy. TLS is terminated at the proxy. There is no in-app password storage at any stage before multi-user.

**Stage 2+ (other users):** OIDC through the proxy, with `get_user()` returning `UserId`. Every repository method takes `user_id` (already present in the schema). Admin-only routes are `/api/jobs/*` and `/api/system/*`. CSRF is not an issue with bearer or proxy auth and no cookies; if cookie sessions are ever added, use `SameSite=Strict` plus a double-submit token.

---

## 11. Dependencies and toolchain

Today: `requirements.txt` lists 9 unpinned names. `pytest` sits in runtime dependencies. There is no Python pin (README says 3.12+, tested on 3.14). `web/package-lock.json` exists (good), and `typescript ~7.0.2` and `vite ^8` are recent majors.

Target:
- `pyproject.toml` (PEP 621) with `requires-python = ">=3.13,<3.15"`, `.python-version` = `3.14` (what is actually tested), and `uv.lock` committed. Runtime dependencies get lower bounds at the current majors (`fastapi>=0.120`, `pydantic>=2.12,<3`, `numpy>=2.3,<3`, `pandas>=2.3`, `scipy>=1.16`, `yfinance>=0.2.66`, `httpx>=0.28`, `pydantic-settings>=2.11`, `apscheduler>=3.11,<4`, `uvicorn[standard]>=0.38`). The exact pins live in the lock. `[dependency-groups] dev = [pytest, hypothesis, pytest-cov, ruff, mypy, pandas-stubs, schemathesis, import-linter, pip-audit]`. Check these floors against `uv lock` output when writing the file; the numbers here are starting points.
- `requirements.txt` is deleted, or generated by `uv export --no-dev` for people without uv. The README setup becomes `uv sync` and the dev command becomes `uv run uvicorn ...`, so `dev.sh` stops hard-coding `.venv/bin/uvicorn`.
- Ruff: `select = ["E","F","I","B","UP","SIM","ANN","PL","RUF"]` with `ANN401` on (bans `Any` annotations). Fix or ignore per file in `engine/` at first, and keep it strict for new packages.
- mypy: `strict = true` for `app.core`, `app.api`, `app.services`, `app.repositories`. `disallow_any_explicit = true` everywhere new. `app.engine`/`app.data` start with `check_untyped_defs` and are ratcheted up (F11). Pyright is an equal choice, but mypy has the numpy and pydantic plugins this codebase needs. Pick one, not both.
- Node: `"engines": {"node": ">=22"}` and an `.nvmrc`. Keep the `package-lock.json` and `npm ci` workflow. Dependabot groups minor updates weekly.

---

## 12. Packaging and deployment

### 12.1 Prerequisite fixes
- SPA fallback (F8): subclass `StaticFiles` (or add a catch-all route) so non-`/api` GETs with no file match return `index.html`. Unknown `/api/*` paths still 404 as JSON.
- Serve `web/dist/assets/*` with `Cache-Control: public, max-age=31536000, immutable` (Vite hashes the filenames) and `index.html` with `no-cache`.

### 12.2 Dockerfile (multi-stage)

```dockerfile
# syntax=docker/dockerfile:1.7
FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.14-slim AS py
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv   # pin to an exact uv tag when writing the file
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY app/ app/
RUN uv sync --frozen --no-dev

FROM python:3.14-slim
RUN useradd --uid 10001 --create-home mosa
WORKDIR /app
COPY --from=py /app /app
COPY --from=web /web/dist /app/web/dist
ENV PATH=/app/.venv/bin:$PATH MOSA_DATA_DIR=/data MOSA_HOST=0.0.0.0 MOSA_SCHEDULER=1 MOSA_LOG_FORMAT=json
VOLUME /data
USER mosa
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/ready')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
```
`--workers 1` is deliberate: the caches, rate limiter and scheduler are per-process ([16](#16-from-single-user-to-multi-user-hosted)).

### 12.3 docker-compose.yml

```yaml
services:
  mosa:
    build: .
    image: ghcr.io/yalicohen12/mosa:${MOSA_TAG:-dev}
    ports: ["127.0.0.1:8000:8000"]      # loopback on the host even though the container binds 0.0.0.0
    env_file: .env                     # SEC_USER_AGENT=..., optional MOSA_AUTH_MODE/MOSA_API_TOKEN
    volumes: ["mosa-data:/data"]
    restart: unless-stopped
volumes:
  mosa-data: {}
```
Damodaran CSVs and the seed `peers.json` go into the volume. A `make seed-data` (or `docker compose run --rm mosa python -m app.data.seed`) copies them from `docs/data` once that is back in git.

### 12.4 Single-command / "single binary"
- **Recommended: wheel + uvx.** Package `web/dist` into the wheel (`app/static/`) at build time with a hatch build hook, publish to GitHub Releases, and run `uvx --from mosa-x.y.z.whl mosa serve`. This is one command, cross-platform, and uv brings Python.
- **PyInstaller/Nuitka single file: P3, research only.** numpy, scipy and pandas make a 150-250 MB binary with slow cold start and per-OS builds. Not worth it for a self-hosted tool when Docker and uvx exist.

### 12.5 Kubernetes (local kind + helm, later)
Chart `deploy/helm/mosa`:
- `StatefulSet` with `replicas: 1` (SQLite on a `ReadWriteOnce` PVC means exactly one writer; the chart refuses `replicas > 1` while `storage.backend=sqlite`), a `volumeClaimTemplate` of 2 Gi, and probes on `/api/health` and `/api/ready`.
- `Service` ClusterIP plus optional `Ingress` (kind: `ingress-nginx` with `extraPortMappings`), with oauth2-proxy annotations when `auth.mode=proxy`.
- `Secret` for `SEC_USER_AGENT` and the API token, and a `ConfigMap` for the other settings.
- Jobs: keep the in-process scheduler. **Do not** use a `CronJob` that mounts the same RWO PVC (a second pod on another node cannot mount it, and two SQLite writers across pods is the failure to avoid). If a k8s-native trigger is wanted, run a `CronJob` with `curlimages/curl` that POSTs to `http://mosa:8000/api/jobs/refresh` with the admin token, so the work stays in the single pod.
- Backup: a backup `CronJob` would also need the RWO PVC, so instead the app's own `backup` job writes `mosa.db` snapshots to `/data/backups` (and Litestream to S3/MinIO in stage 2).
- Verification target: `kind create cluster` (one exists), `helm install mosa deploy/helm/mosa -f values.kind.yaml`, smoke test with `curl /api/ready`.

---

## 13. CI

Blocking prerequisite: `app/data/`, `docs/data/` and `tests/data/` must be back in git (the old `.gitignore` swallowed them). Until then, every backend job fails at import (`app/api/routes.py:8-10`).

`.github/workflows/ci.yml` runs on PRs to `dev`/`main` and pushes to `dev`:

| Job | Steps | Gate |
|---|---|---|
| `python` | `astral-sh/setup-uv` (cache), `uv sync --frozen`, `ruff check`, `ruff format --check`, `mypy app`, `lint-imports` (layer contract), `pytest -m "not network" --cov=app --cov-report=xml`, with coverage floors of 85% for `app/engine` and 70% overall (ratchet) | required |
| `web` | `setup-node@v4` (node 22, npm cache), `npm ci`, `npm run lint` (oxlint, `--deny-warnings` once the 5 existing warnings are fixed), `npx tsc -b`, `npm test`, `npm run build`, bundle budget check (`scripts/check-bundle.mjs`: initial JS ≤ 350 kB gzip) | required |
| `contract` | `uv run python scripts/export_openapi.py`, regenerate `schema.gen.ts` + zod, `git diff --exit-code web/openapi.json web/src/api/`, `pytest tests/contract` (fixtures validate against pydantic) | required |
| `perf` | `pytest -m perf` (engine budgets from [15](#15-performance-budget-for-the-live-slider-loop), thresholds at 3× the target to tolerate shared runners) | required |
| `docker` | `docker/build-push-action` (build only on PRs; push `ghcr.io/...:sha` and `:dev` on `dev`), then `docker run` + `curl /api/ready` smoke | required on `dev`/`main` |
| `security` | `pip-audit`, `npm audit --omit=dev --audit-level=high` | advisory, then required |
| `network` | nightly `schedule:` with `RUN_NETWORK=1`, `SEC_USER_AGENT` from secrets, `pytest -m network`. It catches EDGAR/Yahoo format changes before users do | nightly, opens an issue on failure |

Also: `concurrency: ci-${{ github.ref }}` with cancel-in-progress, and Dependabot (`pip`, `npm`, `github-actions`, weekly, grouped).

---

## 14. Testing strategy

### 14.1 Pyramid for Mosa
| Layer | What | Where | Now → target |
|---|---|---|---|
| Engine golden | hand-calculated DCF (spec 8.1) | `tests/engine/test_dcf_golden.py` | exists; add MC golden at fixed seed (percentiles to 1e-9) and a reverse round-trip |
| Engine properties | hypothesis | `tests/engine/test_properties.py` | new (14.2) |
| Data golden | normaliser on frozen companyfacts JSON for about 15 tickers | `tests/data/` (to restore) | restore; add the known problem tickers (MSFT/AVGO/ORCL/AMD D&A, XOM CIK) as regression cases |
| Service | `CompanyContextService` etc. with fake repos | `tests/services/` | new, replaces monkeypatching `routes.*` |
| Repository | real SQLite in `tmp_path`, migrations applied from scratch and from each historical version | `tests/repositories/` | new |
| Contract | OpenAPI drift, fixtures vs pydantic, schemathesis | `tests/contract/` | new (14.3) |
| API | `TestClient` happy paths and error mapping | `tests/test_api.py` | keep, rewire to DI |
| Frontend unit | vitest for pure helpers (`mc.ts`, `relative.ts`, `bounds.ts`) and store | `web/src/*.test.ts` | exists (12 tests) |
| E2E smoke | Playwright against fixtures: search → company → move slider → value changes; deep link reload | `web/e2e/` | new, P2, runs in CI against `vite preview` with fixtures |
| Network | live EDGAR/Yahoo | `-m network` | nightly only |

### 14.2 Property-based tests (hypothesis) for the engine
Strategy: `st.builds(Assumptions, ...)` that draws each field inside `LIMITS` and rejects invalid cross-field combinations with `assume()` (the model validator raises), plus a `BaseInputs` strategy with revenue 10 to 1e6, shares 1 to 2e4, and debt/cash 0 to 2×revenue. The properties below were picked to catch the bugs a DCF actually gets:
1. **Batch equals scalar.** `dcf_core` on n stacked parameter sets equals n scalar calls (atol 1e-9). This guards the vectorised MC and sensitivity paths.
2. **Monotone in discount rate.** With FCFF > 0 in every year and Gordon terminal, `value(wacc + d) < value(wacc)`.
3. **Monotone in target margin.** For a margin-target increase with tax < 1, value does not fall.
4. **Bridge linearity.** `value(cash + Δ) - value(cash) == Δ / diluted_shares` exactly (rel 1e-9). The same holds for debt, leases and minorities with a negative sign.
5. **Share-split invariance.** Shares × k and price / k give value per share / k and the same upside.
6. **Currency scale invariance.** Scaling revenue, debt, leases, cash and minorities by k leaves value per share × k and margins unchanged.
7. **Reverse round-trip.** If `solve_reverse(var)` is solved, setting `var = implied` gives `|value - price| / price < 1e-4`. The same holds for `MCResult.breakeven`.
8. **Sensitivity centre.** `grid.values[base_cell] == value(a).value_per_share`.
9. **Gordon vs exit consistency.** Setting `exit_ebitda_multiple = terminal.implied_exit_multiple` under the exit method reproduces the Gordon value.
10. **MC degenerate case.** All `sd → 1e-9` gives every percentile ≈ the deterministic value, and `prob_above_price ∈ {0, 1}`.
11. **No NaN leaks.** Every `ValuationResult` that validates has finite `value_per_share` or carries a warning. Every sensitivity cell is a float or `None`.
12. **Defaults are valid.** For random `Fundamentals` built from a strategy, `derive_assumptions` → `scenarios` always returns three `Assumptions` that pass validation (this guards the clamps in `defaults.py:183-207`).

Run with `@settings(max_examples=200, deadline=None)` in CI, and `HYPOTHESIS_PROFILE=thorough` (2,000 examples) nightly.

### 14.3 Contract tests
- **Fixtures are real responses.** `tests/contract/test_fixtures.py` validates every `web/src/fixtures/*.json` against its pydantic model (`ValuationResult`, `SensitivityGrid`, `MCResult`, `MCConfig`, `CompanyView`, `RelativeView`). Today this fails for `valuation.json` (F1), which is exactly why it is needed. Add `scripts/refresh_fixtures.py` to regenerate the fixtures from a running backend.
- **OpenAPI ↔ TS.** The codegen drift check ([4.4](#44-typed-contracts)).
- **Schemathesis** against the app with fake repositories: `schemathesis run --checks all` over the OpenAPI spec. It finds 500s from unexpected input (for example `n` boundaries, NaN-producing assumption combos) and responses that violate their declared schema.

---

## 15. Performance budget for the live-slider loop

Loop: slider `input` → zustand store → `useDebouncedValue` (150 ms valuation, 300 ms sensitivity, `web/src/hooks.ts:135,150`) → `POST /valuation?reverse=true` and `POST /sensitivity` → TanStack Query → React render → ECharts update.

| Stage | Budget (p95, localhost) | Current (measured or estimated) | Action |
|---|---|---|---|
| Debounce (valuation / sensitivity) | 150 / 300 ms | 150 / 300 ms | keep. These are design choices, not costs. |
| Request parse + validation (pydantic `Assumptions`) | ≤ 1 ms | below 1 ms (estimate) | — |
| Context lookup | ≤ 0.1 ms (hit), never a synchronous rebuild | 0 ms when fresh, **seconds** after TTL (F2) | SWR cache ([6](#6-caching)) |
| Engine: valuation + reverse | **≤ 3 ms** | **13.2 ms** | vectorise reverse (F6) |
| Engine: sensitivity 9×7 | ≤ 1 ms | 0.17 ms | — |
| Serialise (5 kB) + ASGI overhead | ≤ 3 ms | about 1-2 ms (estimate) | — |
| Network | ≤ 2 ms local, ≤ 80 ms hosted | — | — |
| Client: parse + store + render result card | ≤ 16 ms (one frame) | not measured | `performance.measure` in dev |
| Client: heatmap/chart update | ≤ 50 ms | not measured | ECharts `setOption` with `notMerge: false`, no re-init |
| **End to end: release → numbers updated** | **≤ 200 ms local, ≤ 350 ms hosted** | about 170 ms + render (fresh cache) | measure in Playwright E2E |
| Monte Carlo 10k (button) | ≤ 100 ms server | 36 ms | — |
| Monte Carlo 50k (UI max) | ≤ 400 ms server | about 180 ms (linear estimate) | hosted: cap at 20k (about 75 ms) |
| Company first load, data cached | ≤ 500 ms | unknown (data layer missing) | measure with Server-Timing |
| Company first load, cold EDGAR | ≤ 5 s with a progress state | "~10 s" for relative peers (UI comment) | refresh pipeline + change detection |
| Initial JS (gzip) | ≤ 350 kB | 940 kB raw bundle (warning hidden by `chunkSizeWarningLimit: 1500`) | lazy-load ECharts per tab; remove the raised limit |

Enforcement:
- `tests/perf/test_engine_budget.py` (`@pytest.mark.perf`): median of 20 runs for `value(reverse=True)` ≤ 3 ms × 3 (CI slack) and `montecarlo.run(10k)` ≤ 100 ms × 3.
- `Server-Timing` on every response, for manual checks in devtools.
- Bundle budget script in CI.
- Optional, P2: skip `reverse` while dragging and request it 400 ms after the last change (`reverse=false` then `reverse=true`). This is only needed if hosted latency matters after F6 is fixed. F6 likely makes it unnecessary.

Engine headroom for hosting: with reverse at about 2 ms, one core serves about 300 slider requests/s. A single-worker uvicorn is therefore not the bottleneck until well past stage 2. Monte Carlo is the CPU hog: a 50k run is about 180 ms, so concurrent MC users are capped by cores. Rate limits ([10](#10-security)) and the `mc_max_n` cap cover this.

---

## 16. From single-user to multi-user hosted

| Stage | Who | Topology | Storage | Auth | What has to change | Trigger to move on |
|---|---|---|---|---|---|---|
| 0. Local (now) | you, on localhost | `./dev.sh` or `docker compose` | `cache.db` + `mosa.db` | none, loopback bind | everything in phases 1-2 below | you want it from your phone or laptop away from home |
| 1. Personal hosted | you, remote | 1 container or 1-replica StatefulSet behind Tailscale/Cloudflare Access/oauth2-proxy | same, plus nightly `.backup` | `proxy` (preferred) or `token` | TLS at the proxy, `auth_mode`, `/api/ready`, backups | a second person asks for an account |
| 2. Small group (≤ 20 users, invite-only) | friends / an investment club | still 1 replica. SQLite is fine: writes are human-paced and reads are cheap | + Litestream to S3/MinIO | OIDC via proxy; `get_user()` → `user_id` | `user_id` passed through all repositories (columns already exist), admin role for jobs, per-user rate limits, **data-licensing review (F12)**, peer overrides per user | sustained concurrency where MC CPU saturates one pod, or a need for zero-downtime deploys |
| 3. Public / multi-tenant | anyone | N API replicas + 1 worker deployment | **Postgres** (user state + `valuation_rows`), **Redis** (L1 cache, rate-limit buckets, single-flight locks, job queue via arq/RQ), data cache in Postgres or object storage | OIDC, real user table, quotas | SQLAlchemy Core + Alembic (ADR 018 trigger), shared EDGAR bucket in Redis (10 rps is **per IP across all replicas**), job worker separated from API, `/api/v1` prefix, licensed price data replacing yfinance | — |

What to do now so stages 1-3 stay cheap (all included in the phases below): the `user_id` columns, repositories behind Protocols (Postgres becomes a new implementation, not a rewrite), the single job entrypoint, settings-driven auth mode, and stateless request handling apart from caches.

What not to do now: Postgres, Redis, multiple workers, an in-app user table, or Kubernetes as the primary runtime. None of these pay off for a single user, and each adds operational work.

---

## 17. Phased roadmap

Effort: S = days, M = 1-2 weeks, L = multi-week. P0 = blocks everything else or is a live risk.

### Phase A - Stabilise and unblock (0-3 weeks)
| # | Item | P | Effort | Depends |
|---|---|---|---|---|
| A1 | Restore `app/data`, `docs/data`, `tests/data` to git (collaborator) | P0 | S | — |
| A2 | uv + `pyproject.toml` + `uv.lock` + `.python-version`; ruff config | P0 | S | — |
| A3 | GitHub Actions CI (python, web, docker build; contract/perf once they exist) | P0 | S-M | A1, A2 |
| A4 | Localhost bind by default; input limits; body-size cap; per-IP rate limit | P0 | S | — |
| A5 | Fix terminal-row PV/fixture drift (F1) and add the fixture contract test | P1 | S | — |
| A6 | Vectorise reverse DCF (F6) and add perf budget tests | P1 | S | — |
| A7 | Typed Settings (pydantic-settings) and `.env.example` | P1 | S | A2 |

### Phase B - Restructure the backend (2-5 weeks)
| # | Item | P | Effort | Depends |
|---|---|---|---|---|
| B1 | C→S→R layering, DI container, import-linter contract | P1 | M | A1 |
| B2 | Typed response models for all endpoints; OpenAPI → TS + zod; client runtime parse; CI drift check | P1 | M | B1 |
| B3 | Bounded single-flight SWR cache (F2, F3) | P1 | S | B1 |
| B4 | Structured logging, request IDs, Server-Timing, `/api/ready`, `/api/system/status` | P1 | S | B1 |
| B5 | mypy (strict for new packages), type the engine escape hatches (F11) | P2 | M | B1 |
| B6 | Hypothesis property suite and MC golden | P1 | S-M | — |

### Phase C - Persistence and freshness (3-6 weeks)
| # | Item | P | Effort | Depends |
|---|---|---|---|---|
| C1 | `mosa.db` + migration runner + backup-before-migrate; migrate `peers.json` | P1 | M | B1 |
| C2 | `data_version` and `assumptions_version` plumbing | P1 | S | C1 |
| C3 | Scenarios, snapshots, watchlists repositories and endpoints (5.5) | P1 | M | C1, C2 |
| C4 | Shared EDGAR/Yahoo token buckets, submissions-based change detection | P1 | M | A1 |
| C5 | `POST /refresh` with cooldown | P1 | S | C4, B3 |
| C6 | Jobs table, `python -m app.jobs`, in-process scheduler, nightly watchlist refresh → `valuation_rows` + auto snapshots | P2 | M | C1, C4 |
| C7 | Screener universe job (weekly) and `/api/screener` | P2 | M | C6 |

### Phase D - Ship it (parallel with C)
| # | Item | P | Effort | Depends |
|---|---|---|---|---|
| D1 | SPA fallback, immutable asset caching, Dockerfile, compose, GHCR publish | P1 | S | A2 |
| D2 | Security headers / CSP, dependency audit, Dependabot | P2 | S | A3 |
| D3 | ECharts code-split and bundle budget | P2 | S | A3 |
| D4 | Wheel with bundled SPA + `uvx` run path | P3 | S | D1 |
| D5 | Helm chart, kind values, smoke test | P3 | M | D1, B4 |
| D6 | Optional auth modes (`token`, `proxy`) | P2 | M | A7, B1 |

### Phase E - Only if going multi-user
E1: data-licensing review (research, S). E2: per-user scoping and admin role (M). E3: Postgres + Alembic + Redis + worker (L). E4: Litestream backups (S).

---

## 18. New ADRs to record
Add these to `docs/architecture/decisions.md` when each one lands:
- **018 - Persistence:** a separate `mosa.db` for user state; a plain-SQL migration runner; switch to SQLAlchemy Core + Alembic when Postgres arrives.
- **019 - Layering:** Controller → Service → Repository with the import-linter contract; the engine stays pure.
- **020 - API contract:** pydantic is the source of truth; TS types and zod are generated from OpenAPI; there is no API path versioning until a third-party client exists.
- **021 - Single worker:** one uvicorn worker per deployment while caches, rate limiters and the scheduler are in-process; multi-replica requires Redis + Postgres.
- **022 - Upstream etiquette:** EDGAR ≤ 8 rps shared bucket, submissions-first change detection, Yahoo ≤ 2 rps with backoff.
Also update `docs/architecture/api.md` (it is missing `montecarlo/defaults`, `peers`, `health`, and the new endpoints) and `overview.md` (repo layout).

## 19. Open questions
1. Where should the screener universe come from? (S&P 500 + 400 constituents need a source; EDGAR has no index membership. Options: a static CSV refreshed quarterly by hand, or "all tickers with `valuation_rows` ever viewed plus watchlists".)
2. Is a second user realistically wanted within 6 months? This decides whether D6/E2 move up.
3. Should nightly auto-snapshots be per watchlist item (more history, more rows) or only when `data_version` changes (fewer, more meaningful rows)? This plan recommends "only on change" plus one per week.
4. Mypy or pyright? This plan picks mypy for the numpy/pydantic plugins. Either is fine; use one.
