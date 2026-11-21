# Decisions (ADR log)

## 001 – FastAPI instead of Flask
User requirement. Gives pydantic validation of assumptions, auto OpenAPI docs, async fetching. Flask code is removed in phase 0.

## 002 – Frontend: Vite + React + TypeScript + ECharts
- The UI is dense interactive state (many linked sliders/inputs, tabs, 6+ chart types). That favours a component framework over server-rendered HTML + HTMX, where each slider tweak would need bespoke partial-swap plumbing.
- React over Vue/Svelte: largest ecosystem for chart/table wrappers and the best AI/tooling support. Svelte would also work; no strong reason to switch.
- ECharts over Plotly/Chart.js: handles heatmap, histogram, floating-bar football field, tornado and dark mode natively, with good performance and a smaller bundle than Plotly.
- Rejected: Streamlit/Dash (fast to start but limited layout control, hard to match Alpha Spread polish); Next.js (SSR/routing not needed for a local tool).

## 003 – Valuation math only in Python
No TS port. Round trip to localhost is negligible vs. cost of two implementations drifting apart. Revisit only if latency becomes noticeable.

## 004 – SQLite + files for cache
Single-user, local. No Postgres.

## 005 – Financials via residual income, scheduled after non-financials
Same engine interface and Monte Carlo, different model and inputs. Tracked in [roadmap](../roadmap/todo.md).

## 006 – Monte Carlo uses correlated draws and constraints
Gaussian copula over inputs; reject/clamp draws where WACC ≤ terminal growth or g ≥ risk-free rate. See [monte-carlo](../models/monte-carlo.md).

## 007 – Share count fallback (decided 2026-11-20)
Diluted shares = latest weighted-average diluted shares from EDGAR when option/RSU detail is missing (basic + data-quality flag if diluted is missing, e.g. XOM). Treasury-method dilution is a later refinement.

## 008 – Loss-making companies (decided 2026-11-20)
v1 applies zero tax on negative EBIT; no NOL/loss-carryforward modelling. Backlog item if it matters for turnaround names.

## 009 – Leases (decided 2026-11-20)
Operating and finance lease liabilities are treated as debt: subtracted in the EV→equity bridge, and the lease interest component is added back to EBIT so lease cost is not counted twice. Where lease interest is not separable, flag `lease_interest_approx` and use lease liability × Kd. Note: some debt tags (`LongTermDebtAndCapitalLeaseObligations`) already include finance leases; do not add them again (see [tag-mapping](../data/tag-mapping.md)).

## 010 – CIK changes, e.g. XOM (decided 2026-11-20)
Small manual override table (`app/data/cik_overrides.py`: ticker → CIK). The resolver also flags any CIK with no `Assets` facts so new cases are noticed, rather than auto-following.

## 011 – Leases in relative-valuation EV (decided 2026-11-20)
Relative multiples use EV = market cap + total debt + NCI + preferred - cash&investments, with operating leases excluded (unlike the DCF bridge in ADR 009). US-GAAP EBITDA/EBIT are after operating lease cost, so excluding the liability keeps numerator and denominator consistent, and it matches `historical_multiples`. Implied prices use the identical bridge, so a company's own multiple round-trips to its price.

## 012 – Who Mosa is for (decided 2026-11-21)
Mosa is a public, open-source, self-hosted tool: one user per install, no accounts and no login. Every user-owned row (saved valuations, snapshots, watchlist, notes) still carries a `user_id` column that defaults to `'local'`, so adding accounts later needs no data migration. The API listens on localhost by default; LAN access is an explicit opt-in. A hosted, multi-user product stays possible but is gated on two things: licensed price data (Yahoo's terms do not allow a hosted or paid service on yfinance) and evidence of demand. Consequences: persistence is designed single-user now (see the planned persistence ADR) with tenancy as a column, not a schema; no auth code until the hosted gate opens.

## 013 – Tailwind CSS + shadcn/ui for the web UI (decided 2026-11-20, supersedes the "plain CSS, no component library" note)
The product owner chose shadcn/ui, which means Tailwind CSS (v4, Vite plugin) and Radix primitives copied into `web/src/components/ui/`. Reasons: accessible widgets (tabs, popover, select, combobox, toggle group, toast) without hand-rolling ARIA and keyboard behaviour, and our tokens already used shadcn names. Consequences: component styling is utility classes; colours come from the existing hex tokens through `@theme inline` (light/dark and domain colours unchanged, contrast ratios unchanged); Radix packages are imported individually and heavy optional pieces (toasts, select, tooltip, search dialog internals) stay out of the company route's first load; `cn` uses a reduced tailwind-merge config to save ~7 kB gzip. Cost: the company route's first-load JS grows from 112 kB to about 153 kB gzip (Search 100 to 126 kB); budgets are tracked in [frontend](frontend.md). Not adopted: a Slider (native range kept), Dialog/Sheet until a screen needs one.

## 015 – AI layer: optional, provider-neutral, own model possible (decided 2026-11-21)
AI features are deferred until saved valuations exist, then built as an optional layer that is off by default. The layer explains numbers and never produces them: all valuation math stays in Python (ADR 003), every number in generated text must come from the model's own results (a numeric-claim guard rejects anything else), and calls run under a hard monthly budget. The layer talks to a small provider interface (`complete`, `count_tokens`, structured output) rather than one vendor's SDK, so a hosted API, a local open-weights model or a model we train ourselves can plug in without touching features. To keep the own-model path open: prompts are versioned, inputs and outputs are stored as structured records (facts, prompt version, output, user rating) that can become an evaluation and training set, and storing them is opt-in per install and never includes credentials. Without a configured provider every AI control shows "AI off" and the app behaves exactly as it does without the layer.

## 016 – Company universe from SEC bulk data, built for more markets (decided 2026-11-21)
The screener, base-rate badges, sector percentiles and default peers share one universe table built weekly from SEC XBRL frames (about 25 tags x 15 fiscal years for every US filer, SIC from submissions), filtered to market cap of about $2B or more for the screener. Not a fixed S&P list: S&P owns that constituent list, it goes stale, and frames is free and official. The table is keyed by `(market, entity_id)` with `source`, `taxonomy` (us-gaap / ifrs-full) and `currency` columns, and each market is a source adapter, so non-US markets (20-F/IFRS filers, other regulators' filings) and other asset types can be added later without a schema change. Values are stored in reporting currency; conversion happens at read time.

## 017 – Data-source identity and user-owned data (decided 2026-11-21)
Today the SEC identity is install configuration: `SEC_USER_AGENT` from the environment or a gitignored `.env`, never committed. In a self-hosted install the person running it is the requester SEC asks to identify. If Mosa is ever hosted, SEC and Yahoo requests use the operator's identity and one shared rate budget (ADR on upstream etiquette), not each end user's. Per-user material goes through one credentials and settings layer resolved per request (user settings, then install config, then none): bring-your-own keys for AI providers and paid data vendors, and user-owned data such as imported holdings, notes and saved valuations. That layer encrypts secrets at rest and never logs them. User-owned data is used to serve that user; using it in aggregate (product analytics, evaluating or training our own model under ADR 015) requires explicit opt-in and anonymisation.

## 018 – Persistence: a separate mosa.db with plain-SQL migrations (decided 2026-11-21)
User work (scenarios, snapshots, watchlists, peer overrides, jobs, nightly valuation rows) lives in `DATA_DIR/mosa.db`, separate from the rebuildable `cache.db` (ADR 004), so clearing the cache can never delete it and each file gets its own backup policy. Schema changes are numbered SQL files in `app/db/migrations/NNNN_name.sql`, applied by `app/core/db.py` at startup (and by `python -m app.db migrate`): one transaction per file, a sha256 checksum per applied file in `schema_migrations` (an edited, already-applied file stops startup), and a `mosa.db.pre-NNNN` copy before migrating a database that already holds data. Connections use WAL, `foreign_keys=ON` and a 5 s busy timeout. Every user-owned table has `user_id TEXT NOT NULL DEFAULT 'local'` (ADR 012). JSON columns hold pydantic-serialised models and are re-validated on read. Not Alembic yet: for a handful of tables in one SQLite file it adds SQLAlchemy and batch-mode `ALTER` weight for no gain; switch to SQLAlchemy Core + Alembic, baselined at the latest SQL migration, when Postgres arrives for a hosted tier.

## 019 – Controller → Service → Repository layering (decided 2026-11-21)
Backend code is split into controllers (`app/api/`: FastAPI routers, request/response models, HTTP mapping only), services (`app/services/`: business rules, may call the engine and repositories, never import FastAPI) and repositories (`app/repositories/`: all SQL and data-layer access, return pydantic models, never import services or FastAPI). Shared infrastructure (database, settings) sits in `app/core/`; the engine stays pure (ADR 003). Services receive repositories through constructors and controllers get services through `Depends`, so tests inject fakes instead of monkeypatching module globals. New features (persistence first) follow this from day one; the existing `routes.py` and `relative.py` move over under issue #40.

## 022 – Upstream etiquette: shared rate limits and change detection (decided 2026-11-21)
Every EDGAR request in the process goes through one token bucket (`app/core/ratelimit.py`): 8 tokens/s with a burst of 2, so no 1-second window exceeds 10 requests, SEC's fair-access limit, whether the caller is a page request, a background cache reload or a job. Every yfinance call goes through `app/data/yahoo.py`: a 2 req/s bucket, retry on `YFRateLimitError`, then a typed `PriceUnavailable`. Retries use full-jitter exponential backoff (or the server's `Retry-After`), 4 tries for EDGAR (403, 429, 5xx and network errors; SEC answers 403 to over-limit clients) and 3 for Yahoo. Change detection is submissions-first: when stored fundamentals are older than 24 h, or the user refreshes, one small `submissions` request gives the newest 10-K/10-Q-type accession (8-Ks and Form 4s are ignored, since they carry no financial statements); if it equals the accession recorded with the stored `companyfacts`, the multi-MB download is skipped. The accession is recorded only once `companyfacts` actually contains it, because the XBRL API can lag `submissions`; if EDGAR can't answer the check, Mosa falls back to the full fetch. The buckets are per process, which is global under the single-worker rule (ADR 021); several workers would need a shared limiter. Counters are at `GET /api/system/status`.

## 023 – Monte Carlo growth and margin widths calibrated from realised errors (decided 2026-11-21)
The default MC widths for year-1 revenue growth and the target EBIT margin are no longer fixed guesses. They are sized from the errors the default assumptions actually made in the point-in-time backtest, scaled by the company's own history: sd(5-year log revenue) = 0.15 + 1.6 x sd(annual revenue growth), converted to a year-1 sd through the growth path's sensitivity; sd(margin) = 0.025 + 0.75 x sd(annual EBIT margin); pooled values when the history has under 3 points. This cut the share of extreme probabilities (below 10% or above 90%) from 40% to 17% and the 1-year Brier score from 0.365 to 0.316 ([mc-calibration](../validation/mc-calibration.md)). WACC, terminal and capex widths stay judgement defaults. Refit when the backtest sample changes; the constants live next to `calibrated_widths` in `app/engine/montecarlo.py`.
