# Mosa

**Valuation with error bars. Open source, runs on your machine.**

For self-directed investors and finance learners who want to know not just what a US stock is worth, but how wrong they can be before they lose money. Mosa turns a DCF into a distribution: the chance the value beats today's price, the price's percentile inside that range, and which assumptions move it. Every formula is open, every assumption is a slider you can change, and a valuation is a file you can hand to someone else.

> **Not investment advice.** Mosa is an educational and analytical tool. Results depend on assumptions you choose or accept and on data that may be incomplete, delayed or wrong. Nothing here is investment advice or a recommendation to buy, sell or hold any security. The in-app Methodology page (`/methodology`) explains every model.

## What you get
- **A distribution, not a number.** Monte Carlo with correlated draws (Gaussian copula, 10,000 runs): P(value > price), the value range, a tornado of the drivers and the breakevens. Its widths are calibrated on a point-in-time backtest (ADR 023).
- **What the price implies.** Reverse DCF: the growth, margin, WACC or terminal growth the market is pricing in, said in words.
- **Live, honest assumptions.** Sliders recompute while you drag; each default shows where it came from, and base-rate strips show how it compares with real US companies of the same size and industry (SEC XBRL frames, about 15,700 filers).
- **Several lenses.** Scenario DCF (bear / base / bull), relative valuation against peers and the company's own history, residual income for banks and other financials, and full financial statements.
- **Your work stays yours.** Snapshots with "what changed since", named scenarios, a watchlist with new-filing badges, `.mosa.json` valuation files, Excel export with live formulas, a share card. No account, no telemetry.
- **Scriptable.** A `mosa` command line and an MCP server, so agents get the same numbers as the app.

## How it compares
As of November 2026, from public product pages and reviews ([market plan](docs/plans/02-market-intelligence.md), sources listed there). ✅ yes · ◐ partial · ❌ no · ? not verified.

| | Mosa | Alpha Spread | Simply Wall St | Spreadsheet |
|---|---|---|---|---|
| Monte Carlo value distribution | ✅ | ❌ | ❌ | ◐ add-in or code |
| P(value > price) | ✅ | ❌ | ❌ | ◐ |
| Reverse DCF | ✅ | ? | ❌ | manual |
| Formulas open to inspect | ✅ code + `docs/models/` | ◐ | ◐ method on GitHub | ✅ |
| Self-hosted, no account | ✅ | ❌ | ❌ | ✅ |
| Price | free | $144–240/yr | about $131–258/yr | free |

## What Mosa is not
- **Not a stock picker.** The backtest (`docs/validation/`) found that the default value-to-price ratio does **not** rank future returns (rank correlation about zero, 2014–2020). Mosa helps you test your own assumptions and see the risk in them; it does not tell you what to buy.
- **US filers only**, from SEC EDGAR; foreign filers (20-F) and REITs and insurers are not supported yet.
- **No screener yet**, no consensus estimates, no real-time prices (Yahoo Finance prices are delayed and for personal use only, which is also why Mosa is self-hosted rather than a hosted service; see [data licensing](docs/data/licensing.md)).
- **Free data has gaps.** Data-quality notes on each company say what was missing, carried forward or flagged.

## Quick start
From source: run `scripts/setup.sh` once (installs dependencies, asks for your SEC name and email, fetches the Damodaran tables), then `tilt up -f manifests/Tiltfile`. Or with Docker:
```bash
cp .env.example .env              # set SEC_USER_AGENT="Your Name you@example.com" (SEC requires it)
docker compose -f manifests/docker-compose.yml up -d --build      # then open http://localhost:8000
```
Or run from source with Tilt (`tilt up -f manifests/Tiltfile`) or `manifests/dev.sh`, below.

## Prerequisites
- [uv](https://docs.astral.sh/uv/) (installs the pinned Python 3.14 from `.python-version` if you don't have it); Python 3.12+ is supported
- Node.js 20+ with npm

## Setup (once)
```bash
uv sync                  # .venv with the exact versions in uv.lock, including test and lint tools
npm --prefix web ci
```
Without uv: `python -m venv .venv && .venv/bin/pip install -r requirements.txt` (exported from `uv.lock`, same pins).
Dependencies live in `pyproject.toml`; after changing them run `uv lock` and
`uv export --format requirements-txt --no-hashes --no-emit-project --locked -o requirements.txt` (CI checks both are current).

## Run
With [Tilt](https://tilt.dev) (recommended): copy `.env.example` to `.env`, set `SEC_USER_AGENT`, then
```bash
tilt up        # Tilt UI :10350, API :8000, Mosa UI :5173; `tilt down` to stop
```
The Tilt UI also has manual `tests-backend` and `tests-web` buttons. Without Tilt:
```bash
SEC_USER_AGENT="your name you@example.com" manifests/dev.sh   # API :8000, UI :5173
```
SEC EDGAR requires an identifying User-Agent (a name and an email address). `manifests/dev.sh` starts uvicorn with reload on `:8000` and Vite on `:5173`; Vite proxies `/api` to the API. Both bind `127.0.0.1` by default. To reach Mosa from other devices on your LAN, opt in with `HOST=0.0.0.0 manifests/dev.sh` (or `HOST=0.0.0.0 tilt up -f manifests/Tiltfile`); the app has no authentication, so anyone on that network can use it.

UI only, against bundled fixtures (no backend or network needed):
```bash
VITE_USE_FIXTURES=1 npm --prefix web run dev
```

Production-style: `npm --prefix web run build`, then run `.venv/bin/uvicorn app.main:app`; FastAPI serves `web/dist` on `:8000`.

## Docker
```bash
cp .env.example .env            # set SEC_USER_AGENT
docker compose -f manifests/docker-compose.yml up -d --build    # http://localhost:8000
```
One container serves the API and the built web app, as a non-root user, published on `127.0.0.1` only (there is no login). Data lives in the `mosa-data` volume. Hashed `/assets/` files are cached for a year; `index.html` is revalidated, so a rebuild shows up on reload.

## Configuration
Set these in the environment or in `.env` (see `.env.example`); the environment wins. They are read once at startup into typed settings (`app/core/settings.py`). A missing or email-less `SEC_USER_AGENT` doesn't stop the app (cached data and fixtures still work), but live SEC requests fail with a clear message.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `SEC_USER_AGENT` | yes | none | Identifies you to SEC EDGAR |
| `DATA_DIR` | no | `./data` | `cache.db` (rebuildable cache), `mosa.db` (your saved work, incl. custom peer sets; a legacy `peers.json` is imported once), raw JSON, Damodaran CSVs |
| `MOSA_VERSION` | no | `dev` | Stored on every snapshot; a release tag or commit sha in deploys |
| `MOSA_LOG_LEVEL` / `MOSA_LOG_FORMAT` | no | `INFO` / `text` | Log verbosity; `json` emits one JSON object per line |
| `MOSA_ALLOWED_HOSTS` | no | `localhost,127.0.0.1` | Host headers the API accepts (blocks DNS rebinding); `*` allows any, and `HOST=0.0.0.0 manifests/dev.sh` sets that |
| `VITE_USE_FIXTURES` | no | unset | Frontend uses `web/src/fixtures/` instead of the API |

## Tests
```bash
.venv/bin/pytest                                                   # offline tests
RUN_NETWORK=1 SEC_USER_AGENT="..." .venv/bin/pytest -m network     # live data tests
npm --prefix web test                                              # vitest
npm --prefix web run lint                                          # oxlint
.venv/bin/ruff check app tests scripts && .venv/bin/mypy           # lint + types
```

CI runs lint, types, the offline tests and the web build on every PR. The live-data tests also run nightly (`Nightly network tests` workflow) once a repository owner adds the `SEC_USER_AGENT` secret (Settings > Secrets and variables > Actions); until then that workflow skips with a notice. Dependabot opens grouped weekly update PRs against `dev`.

## Command line
`scripts/mosa` runs the same valuations from a shell (link it onto your PATH: `ln -s "$PWD/scripts/mosa" ~/.local/bin/mosa`):
```bash
mosa value AAPL                                   # summary
mosa value AAPL --set ebit_margin_target=30% --json   # full engine result
mosa reverse MSFT · mosa mc KO --n 10000 · mosa relative AVGO · mosa baserates AAPL · mosa stress CAT
mosa export AAPL --out aapl.json                  # assumptions, result and data version
mosa refresh AAPL                                 # re-check SEC filings and prices
```
`--scenario bear|base|bull` picks the default scenario, `--set field=value` overrides an assumption (repeatable). Exit codes: 0 ok, 2 bad input, 3 data unavailable or unsupported, 4 rate limited.

## Agents (MCP)
Mosa is also an MCP server: `python -m app.mcp_server` over stdio, or `http://localhost:8000/mcp/` while the API runs. Tools, setup and a client config snippet: [docs/mcp.md](docs/mcp.md).

## Docs
- [docs/README.md](docs/README.md): vision, architecture, models
- [docs/plans/](docs/plans/): product, system, design and market plans
- [docs/data/licensing.md](docs/data/licensing.md): data-source terms and what they allow (self-hosted vs hosted)
- Work is tracked in [GitHub issues](https://github.com/yalicohen12/Mosa/issues)

## Licence
Mosa is licensed under [AGPL-3.0-or-later](LICENSE). The valuation engine in `app/engine/` is licensed under [Apache-2.0](app/engine/LICENSE), so it can be reused in notebooks and other tools. See [CONTRIBUTING.md](CONTRIBUTING.md) and ADR 014 in `docs/architecture/decisions.md`.
