# Phase 5 – interface contract (data ⇄ engine ⇄ API ⇄ web)

Fixed so three agents can work in parallel. Parent spec: [phase-5-residual-income](phase-5-residual-income.md). Change a name here only by editing this file and telling the others.

## 1. Data (`app/data/models.py`, already committed)
`Fundamentals.financials: Financials | None` (`FinPeriod` per FY, plus `ttm`). Filled by `normalize.py` only when `sector_model == "residual_income"`. Flags go in `quality.flags` with codes `ri_no_ni`, `ri_equity_negative`, `ri_few_years`.

## 2. Engine (`app/engine/residual_income.py`, `app/engine/ri_defaults.py`)
```python
class RIAssumptions(BaseModel):   # pydantic, frozen-style like Assumptions in schemas.py
    horizon_years: int = 10
    roe_start: float              # first forecast year ROE
    roe_end: float                # sustainable ROE after the fade
    payout: float                 # (dividends + buybacks) / NI, 0..0.95
    cost_of_equity: float         # Ke = rf + beta*ERP, explicit (no WACC)
    terminal_growth: float        # <= risk_free, Ke - g >= 1pt
    use_tangible: bool            # opening book = tangible vs total common equity
    persistence: float = 1.0      # omega in [0,1]; <1 = excess returns decay in the terminal value
    risk_free: float
class RIBase:                     # dataclass
    book_value_ps: float          # opening BV per share (tangible or total as chosen by derive; both below)
    tangible_bv_ps: float; total_bv_ps: float
    price: float; diluted_shares: float   # diluted_shares in millions like BaseInputs
```
Functions (same style/vectorisation as `dcf.py`, NaN for invalid cells):
- `ri_value(base, a) -> RIResult{value_per_share, bv0, tv_pv, tv_share, rows:[{year, roe, bv_open, ri, pv}]}`
- `ri_core(...)` vectorised, reused by sensitivity and Monte Carlo
- `derive_ri_assumptions(fin: Financials, macro: MacroInputs, price, shares_m) -> (RIAssumptions, prov: dict[str,str], dq: list[{field,severity,msg}], anchors | None)`, `ri_scenarios(base, anchors)` -> bear/base/bull (shift roe_end and Ke), `ri_base_from_financials(fin, price, splits)`
- `reverse_ri(base, a) -> solves roe_end for market price`, `ri_sensitivity(base, a, ...)` (Ke × roe_end grid), `ri_montecarlo.run(base, a, n, seed, cfg=None)` returning the existing MC result shape (`percentiles`, `prob_above_price`, `histogram`, `tornado`, `breakeven`).

## 3. API JSON (the web fixtures are the reference; the API agent conforms the endpoints to them)
`GET /api/company/{t}` when financial: `{status:"ready", model:"ri", ticker,name,sector,industry,as_of,price, price_history, history:[{label, book_value_ps, tangible_bv_ps, eps, roe, rotce, payout}], default_assumptions:{bear,base,bull: RIAssumptions}, default_provenance:{field:str}, scenario_values:{bear,base,bull,blended}, data_quality:[{field,severity,msg}]}`.
`POST /api/valuation/{t}` body `{assumptions: RIAssumptions}` -> `{value_per_share, bv0, tv_pv, tv_share, rows, margin_of_safety, reverse: {roe_end_implied}}`. Sensitivity and MC endpoints keep their paths and response shapes, with `model:"ri"` in the request.
`model` discriminator: `"fcff"` (default, existing) | `"ri"`.
