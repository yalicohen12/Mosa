# Mosa

Know what a stock is worth, and how wrong you can be before you lose money.

Self-hosted margin-of-safety stock valuation for US large and mid caps: scenario DCF, relative valuation and Monte Carlo, on free data (SEC EDGAR, Yahoo Finance, FRED). FastAPI + React.

> **Not investment advice.** Mosa is an educational and analytical tool. Results depend on assumptions you choose or accept and on data that may be incomplete, delayed or wrong. Nothing here is investment advice or a recommendation to buy, sell or hold any security. The in-app Methodology page (`/methodology`) explains every model.

## Prerequisites
- Python 3.12+ (tested on 3.14)
- Node.js 20+ with npm

## Setup (once)
```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
npm --prefix web ci
```

## Run
With [Tilt](https://tilt.dev) (recommended): copy `.env.example` to `.env`, set `SEC_USER_AGENT`, then
```bash
tilt up        # Tilt UI :10350, API :8000, Mosa UI :5173; `tilt down` to stop
```
The Tilt UI also has manual `tests-backend` and `tests-web` buttons. Without Tilt:
```bash
SEC_USER_AGENT="your name you@example.com" ./dev.sh   # API :8000, UI :5173
```
SEC EDGAR requires an identifying User-Agent (a name and an email address). `dev.sh` starts uvicorn with reload on `:8000` and Vite on `:5173`; Vite proxies `/api` to the API. Both bind `127.0.0.1` by default. To reach Mosa from other devices on your LAN, opt in with `HOST=0.0.0.0 ./dev.sh` (or `HOST=0.0.0.0 tilt up`); the app has no authentication, so anyone on that network can use it.

UI only, against bundled fixtures (no backend or network needed):
```bash
VITE_USE_FIXTURES=1 npm --prefix web run dev
```

Production-style: `npm --prefix web run build`, then run `.venv/bin/uvicorn app.main:app`; FastAPI serves `web/dist` on `:8000`.

## Docker
```bash
cp .env.example .env            # set SEC_USER_AGENT
docker compose up -d --build    # http://localhost:8000
```
One container serves the API and the built web app, as a non-root user, published on `127.0.0.1` only (there is no login). Data lives in the `mosa-data` volume. Hashed `/assets/` files are cached for a year; `index.html` is revalidated, so a rebuild shows up on reload.

## Configuration
| Variable | Required | Default | Purpose |
|---|---|---|---|
| `SEC_USER_AGENT` | yes | none | Identifies you to SEC EDGAR |
| `DATA_DIR` | no | `./data` | `cache.db` (rebuildable cache), `mosa.db` (your saved work, incl. custom peer sets; a legacy `peers.json` is imported once), raw JSON, Damodaran CSVs |
| `FRED_API_KEY` | no | none | Unused: the FRED CSV endpoint needs no key |
| `MOSA_ALLOWED_HOSTS` | no | `localhost,127.0.0.1` | Host headers the API accepts (blocks DNS rebinding); `*` allows any, and `HOST=0.0.0.0 ./dev.sh` sets that |
| `VITE_USE_FIXTURES` | no | unset | Frontend uses `web/src/fixtures/` instead of the API |

## Tests
```bash
.venv/bin/pytest                                                   # offline tests
RUN_NETWORK=1 SEC_USER_AGENT="..." .venv/bin/pytest -m network     # live data tests
npm --prefix web test                                              # vitest
npm --prefix web run lint                                          # oxlint
.venv/bin/pip install -r requirements-dev.txt && .venv/bin/ruff check app tests scripts && .venv/bin/mypy   # lint + types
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
