# Architecture Overview

```
 Browser (React + Vite + TS + ECharts)
        │  JSON over HTTP (debounced on slider change)
        ▼
 FastAPI app ──────────────┬─ /api routes (thin)
                           ├─ engine/   DCF, residual income, relative, Monte Carlo (pure functions, numpy)
                           └─ data/     fetchers + normalizer + cache
                                         │
                       SQLite cache ◄────┤ EDGAR companyfacts, Yahoo (yfinance), FRED, Damodaran CSVs
```

## Moving parts
| Part | Responsibility | Doc |
|---|---|---|
| Data layer | Fetch, cache, normalise raw filings/prices into a clean per-ticker `Fundamentals` object | [data-layer](data-layer.md) |
| Engine | Pure functions: `(Fundamentals, Assumptions) -> ValuationResult`. No I/O. | [engine](engine.md) |
| API | FastAPI endpoints, pydantic schemas, serves the built frontend in prod | [api](api.md) |
| Frontend | Inputs, sliders, charts | [frontend](frontend.md) |

## Key design rules
- **Single source of valuation math:** Python engine only. DCF is ms, Monte Carlo (10k draws, numpy) is well under a second, so a localhost round trip per slider change is fine. No TypeScript port of the models.
- **Engine is pure and I/O-free** so it is unit-testable and reusable by the API, scripts and notebooks.
- **Data layer owns messiness** (tag fallbacks, Q4 derivation, restatements). The engine sees only normalised fields.
- **Sector routing:** `Fundamentals.sector_model` selects `fcff` or `residual_income`.

## Repo layout (target)
```
app/
  main.py            FastAPI app
  api/               routers + schemas
  engine/            dcf.py, residual_income.py, relative.py, montecarlo.py, sensitivity.py
  data/              edgar.py, prices.py, macro.py, normalize.py, cache.py
tests/
web/                 Vite React app
docs/
```
