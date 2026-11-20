# Valuation Engine

Pure Python/numpy package `app/engine/`. No network, no DB.

## Contract
```
value(fundamentals, assumptions) -> ValuationResult
sensitivity(fundamentals, assumptions, x_param, y_param) -> grid
monte_carlo(fundamentals, assumptions, distributions, n, seed) -> MCResult
```

- `Assumptions`: per-year revenue growth, margin path, tax, capex/D&A intensity, NWC, WACC inputs (or direct WACC), terminal method (growth or exit multiple) + value. Scenario presets (bear/base/bull) are just named `Assumptions`.
- `ValuationResult`: per-year forecast table, PV of FCF, terminal value and its share of EV, EV, equity value, per-share value, margin of safety vs price, implied-by-price (reverse DCF) solves.
- Models implement one interface so sector routing is a lookup: `fcff` (v1), `residual_income` (later).

## Modules
| File | Purpose |
|---|---|
| `dcf.py` | FCFF DCF ([model](../models/dcf-fcff.md)) |
| `residual_income.py` | Financials ([model](../models/residual-income.md)) |
| `relative.py` | Multiples vs peers/history ([model](../models/relative-valuation.md)) |
| `sensitivity.py` | 2-D grid, tornado (one-at-a-time ± shocks) |
| `montecarlo.py` | Sampling + correlated draws ([model](../models/monte-carlo.md)) |
| `reverse.py` | Solve for the assumption that makes value = price |

## Testing
Golden-value tests against hand-calculated DCFs; property tests (value monotonic in growth, decreasing in WACC); Monte Carlo seeded and checked for convergence.
