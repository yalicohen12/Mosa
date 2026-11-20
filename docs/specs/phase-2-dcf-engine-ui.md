# Spec: Phase 2 – DCF Engine + Live-Slider UI

Status: draft. Scope = roadmap Phase 2. Depends on Phase 1 (`Fundamentals`, see `phase-1-data-layer.md`; not redefined here). Related: [engine](../architecture/engine.md), [api](../architecture/api.md), [frontend](../architecture/frontend.md), [dcf-fcff](../models/dcf-fcff.md).

## 0. Conventions
- Rates are **decimals** (0.10 = 10%), never percents. The UI formats them.
- Money in **USD millions**, shares in **millions**, per-share in USD. Conversion from raw `Fundamentals` (USD) happens once in `engine/inputs.py`.
- Year index t = 1..N is the forecast year; t = 0 is TTM base. Fiscal-year labels = last FY end year + t.
- Engine is pure (no I/O). Only `engine/inputs.py` touches `Fundamentals`.
- Field names read from `Fundamentals` below are the data-layer.md sketch names; reconcile with phase-1 spec at implementation (open question Q1).

## 1. Schemas (`app/engine/schemas.py`, pydantic v2)

### 1.1 `Assumptions`
| Field | Type | Default (if omitted) | Constraint |
|---|---|---|---|
| `horizon_years` | int | 10 | 5..10 |
| `revenue_growth_y1` | float | derived (§3) | -0.30..0.60 |
| `revenue_growth_end` | float \| None | None = `terminal_growth` | -0.30..0.60; growth in year N |
| `growth_path` | list[float] \| None | None | if given, len == horizon, overrides y1/end/fade |
| `ebit_margin_start` | float | derived (TTM margin) | -1..0.80 |
| `ebit_margin_target` | float | derived | -1..0.80 |
| `margin_converge_years` | int | min(5, horizon) | 1..horizon |
| `tax_rate` | float | derived | 0..0.40 |
| `da_pct_rev_start`, `da_pct_rev_end` | float | derived (equal) | 0..0.30 |
| `capex_pct_rev_start`, `capex_pct_rev_end` | float | derived (equal) | 0..0.40 |
| `nwc_pct_delta_rev` | float | derived | -0.30..0.60 (ΔNWC = this × ΔRevenue) |
| `sbc_pct_rev` | float | derived | 0..0.30 |
| `sbc_treatment` | `"expense"` \| `"addback"` | `"expense"` | |
| `wacc_override` | float \| None | None | 0.03..0.25 |
| `risk_free` | float | FRED 10y | 0..0.10 |
| `beta` | float | derived | 0.2..3.0 |
| `equity_risk_premium` | float | Damodaran | 0.02..0.10 |
| `specific_premium` | float | 0.0 | 0..0.10 |
| `cost_of_debt_pretax` | float | derived | 0..0.20 |
| `debt_weight` | float | derived | 0..0.80 (D/V) |
| `terminal_method` | `"gordon"` \| `"exit_multiple"` | `"gordon"` | |
| `terminal_growth` | float | `min(0.025, risk_free-0.0025)` | -0.02..0.06 |
| `exit_ebitda_multiple` | float | derived | 2..40 |
| `mid_year` | bool | True | |

Derived properties (computed, not stored): `wacc` = `wacc_override` or `(1-debt_weight)*(risk_free + beta*equity_risk_premium + specific_premium) + debt_weight*cost_of_debt_pretax*(1-tax_rate)`.

Cross-field validators (`model_validator(mode="after")`, errors → HTTP 422 with field path):
1. `wacc - terminal_growth >= 0.005` (hard floor 50 bp; msg "WACC must exceed terminal growth"). Applies for both terminal methods (g is still used for implied-g reporting; for `exit_multiple` this check is a warning in `ValuationResult.warnings`, not an error).
2. `terminal_growth <= risk_free` (Gordon only; warning for exit_multiple).
3. `growth_path` length == `horizon_years`.
4. `margin_converge_years <= horizon_years`.
Defaults are never filled by the model itself: the API requires a full `Assumptions` body; defaults come from `default_assumptions` in the company response (§3). Pydantic field defaults above are only the *static* ones (horizon, sbc_treatment, specific_premium, terminal_method, mid_year, `margin_converge_years`).

### 1.2 Scenario presets
`ScenarioSet = {bear: Assumptions, base: Assumptions, bull: Assumptions}` built by `engine/defaults.py::scenarios(base)` as deltas on base (then re-clamped to constraints; g re-capped at rf and wacc-0.005):

| Field | bear | bull |
|---|---|---|
| `revenue_growth_y1` | −0.03 | +0.03 |
| `ebit_margin_target` | −0.02 | +0.02 |
| `wacc_override` (set to base wacc ±) | +0.010 | −0.005 |
| `terminal_growth` | −0.005 | +0.0025 |
| `exit_ebitda_multiple` | ×0.8 | ×1.2 |
Blended value uses fixed weights 25/50/25 (shown in header; editable weights = later).

### 1.3 `ValuationResult`
```
ForecastRow:
  year_index:int, fiscal_year:int, revenue, growth, ebit_margin, ebit, taxes, nopat,
  da, capex, delta_nwc, sbc_addback, fcff, discount_period, discount_factor, pv_fcff   # money floats in $M
ValuationResult:
  ticker:str, as_of:date, currency:"USD"
  wacc:float, terminal_growth:float, terminal_method:str
  forecast:list[ForecastRow]
  sum_pv_fcff:float
  terminal: {method, tv_gordon, tv_exit, tv_used, implied_exit_multiple, implied_growth,
             pv_tv, tv_share_of_ev}                 # tv_* are values at end of year N ($M)
  enterprise_value:float
  bridge: {debt, leases, minorities, preferred, cash_and_investments, net_adjustments}
  equity_value:float
  diluted_shares:float                # millions
  value_per_share:float
  price:float|None
  upside:float|None                   # value/price - 1
  margin_of_safety:float|None         # 1 - price/value (None if value<=0)
  reverse: {growth_y1, ebit_margin_target, wacc, terminal_growth}: ReverseSolve | None
  warnings:list[str]                  # e.g. "TV share 82% > 75%", "negative FCFF in terminal year"
ReverseSolve: {solved:bool, implied:float|None, current:float, reason:str|None}
```
If equity_value ≤ 0, `value_per_share` is still returned (can be negative); `margin_of_safety=None`.

## 2. DCF engine (`app/engine/`)

### 2.1 Files and signatures
```python
# inputs.py
@dataclass(frozen=True)
class BaseInputs:            # all $M / M shares
    revenue_ttm: float; fiscal_year_end: int
    debt: float; leases: float; minorities: float; preferred: float; cash: float
    diluted_shares: float; price: float | None
def base_from_fundamentals(f: Fundamentals, price: float | None) -> BaseInputs

# dcf.py
@dataclass
class ParamArrays:           # each field: float | np.ndarray shape (n,), broadcast
    growth_y1, growth_end, margin_start, margin_target, tax, da_start, da_end,
    capex_start, capex_end, nwc, sbc, wacc, g, exit_mult  # + scalars: N, converge_years, mid_year, sbc_addback, method
    growth_path: np.ndarray | None   # (n,N) or (N,)
def params_from(a: Assumptions) -> ParamArrays
def dcf_core(base: BaseInputs, p: ParamArrays, *, detail: bool=False) -> dict[str, np.ndarray]
    # returns value_per_share (n,), ev (n,), tv_share (n,); with detail=True also (n,N) forecast matrices
def value(base: BaseInputs, a: Assumptions, *, reverse: bool=True) -> ValuationResult
# reverse.py
def solve_reverse(base, a, var: Literal["growth_y1","ebit_margin_target","wacc","terminal_growth"]) -> ReverseSolve
# sensitivity.py
def sensitivity(base, a, x: AxisSpec, y: AxisSpec) -> SensitivityGrid
# defaults.py
def derive_assumptions(f: Fundamentals, macro: MacroInputs, price: float) -> Assumptions   # §3
def scenarios(base: Assumptions) -> ScenarioSet
```
`dcf.py` also exposes `value_per_share_batch(base, p) -> np.ndarray` (thin wrapper over `dcf_core`) for Phase 4.

### 2.2 Algorithm (per path; all steps vectorised with numpy broadcasting)
Let N=`horizon`, t = arange(1..N) shape (N,), params shape (n,1) so matrices are (n,N).
1. **Growth**: if `growth_path` given use it; else `g_t = g1 + (gN − g1)·(t−1)/(N−1)` (N=1 guarded; N≥5 anyway), `gN = revenue_growth_end ?? terminal_growth`.
2. **Revenue**: `Rev_t = Rev_0 · cumprod(1+g_t)`, `Rev_0` = TTM revenue.
3. **Margin**: `m_t = m_start + (m_target − m_start)·min(t/K,1)`, K=`margin_converge_years`. `EBIT_t = Rev_t·m_t`. (GAAP EBIT already includes SBC expense.)
4. **Tax**: `taxes_t = max(EBIT_t,0)·tax` (no tax shield on losses; NOL modelling out of scope). `NOPAT = EBIT − taxes`.
5. **D&A, Capex**: `x_t = x_start + (x_end − x_start)·t/N`, times `Rev_t`.
6. **ΔNWC**: `nwc · (Rev_t − Rev_{t−1})`.
7. **SBC**: `sbc_addback_t = sbc_pct·Rev_t` if `sbc_treatment=="addback"` else 0. (Default: SBC is a real cost, already inside EBIT, nothing added back. Dilution is not additionally modelled in either mode.)
8. **FCFF** = `NOPAT + D&A − Capex − ΔNWC + sbc_addback`.
9. **Discounting**: period `d_t = t − 0.5` if mid_year else `t`; `DF_t = (1+WACC)^−d_t`; `PV_t = FCFF_t·DF_t`.
10. **Terminal year (N+1) normalisation**: `Rev_{N+1} = Rev_N(1+g)`; margin = `m_N`; D&A% = `da_end`; capex% = `max(capex_end, da_end)` (capex never below D&A in perpetuity); ΔNWC = `nwc·(Rev_{N+1} − Rev_N)`; SBC add-back per step 7; tax as step 4. → `FCFF_{N+1}`.
11. **TV at end of year N** (`tv_*` always expressed at t=N so both methods compare and discount identically):
    - Gordon: `TV_g = FCFF_{N+1}/(WACC − g)`; if mid_year multiply by `(1+WACC)^0.5` (flows arrive mid-year).
    - Exit: `TV_x = EBITDA_N · multiple`, `EBITDA_N = EBIT_N + D&A_N` (SBC expensed in both modes).
    - `tv_used` per `terminal_method`; `PV_TV = tv_used·(1+WACC)^−N` (year-end, not mid-year, for both).
    - Cross-reports: `implied_exit_multiple = TV_g/EBITDA_N`; `implied_growth` (from exit) = `(T·WACC − FCFF_N)/(T + FCFF_N)` with `T = TV_x/(1+WACC)^(0.5·mid_year)`. This is an approximation (uses FCFF_N, not normalised N+1); label "≈" in UI.
12. **EV** = `ΣPV_t + PV_TV`; `tv_share = PV_TV/EV`.
13. **Bridge**: `Equity = EV − debt − leases − minorities − preferred + cash_and_investments`. `Value/share = Equity / diluted_shares`.
    - `diluted_shares` = basic shares outstanding + RSUs/PSUs + options via treasury method **at the current price** (avoids circularity with value); fallback: latest weighted-average diluted shares, with a data-quality warning. Built in `base_from_fundamentals` (Q2).
14. Invalid combos (WACC − g < 0.005 in a batch draw) → `NaN` in array mode; scalar path raises validation error earlier.
15. `warnings`: tv_share>0.75; terminal FCFF ≤ 0; equity ≤ 0; `price` missing.

### 2.3 Array-friendliness (Phase 4 reuse)
- No Python loops over draws; only over nothing at all (the N dimension is vectorised via `cumprod`/broadcasting). Every `ParamArrays` field accepts scalar or (n,) array; scalar call = n=1, squeezed in `value()`.
- `dcf_core` never builds pydantic objects; `value()` is the only place that does. Horizon N, `mid_year`, `terminal_method`, `sbc_treatment` are scalar per batch (MC samples continuous params only).
- `detail=False` skips (n,N) output retention except what's needed; memory for n=10k, N=10 is ~800 KB per matrix, fine.
- Reverse and sensitivity use the same batch path (§4, §5): one array call per grid.
- Determinism: no RNG in this phase.

## 3. History-based defaults (`defaults.py::derive_assumptions`)
Inputs: `Fundamentals` annual rows (last ≤5 FY) + TTM, `MacroInputs{risk_free, erp, industry_beta, industry_ev_ebitda}`, price. Notation: FY series with fewer than 3 points → fall back as noted and add a flag to `data_quality`.

| Assumption | Rule | Fallback / clamp |
|---|---|---|
| `revenue_growth_y1` | `0.6·CAGR_3y(revenue FY) + 0.4·yoy_TTM` (use 5y CAGR if ≥6 FYs else 3y) | clamp [−0.10, 0.30]; <3 FYs → TTM yoy only |
| `revenue_growth_end` | None (= terminal g) | |
| `ebit_margin_start` | TTM EBIT / TTM revenue | |
| `ebit_margin_target` | median(FY EBIT margins, last 5, + TTM) | clamp to `start ± 0.05`; [−0.10, 0.60] |
| `margin_converge_years` | 5 | |
| `tax_rate` | mean over last 3 FY of `tax / (net_income + tax)` (excluding years with pretax ≤ 0) | clamp [0.10, 0.28]; none valid → 0.21 + flag |
| `da_pct_rev_start/end` | mean 3 FY of D&A/revenue (start = end) | |
| `capex_pct_rev_start/end` | mean 3 FY of capex/revenue (start = end) | |
| `nwc_pct_delta_rev` | median over last 4 FY pairs of `ΔNWC/ΔRevenue`, NWC = (current assets ex cash − current liabilities ex debt) from working-capital items | clamp [−0.20, 0.40]; missing → 0.05 + flag |
| `sbc_pct_rev` | mean 3 FY SBC/revenue | missing → 0 + flag |
| `risk_free` | latest FRED 10y | |
| `equity_risk_premium` | latest Damodaran implied ERP | |
| `beta` | `(2/3)·beta_regression(5y weekly vs SPY) + (1/3)·1.0` (Blume) | regression missing → industry beta |
| `cost_of_debt_pretax` | TTM interest expense / mean(debt, 2 FY) | clamp [rf+0.005, rf+0.06]; no debt → rf+0.015 |
| `debt_weight` | `(debt+leases)/(debt+leases+market_cap)`, market_cap = price × diluted shares | clamp [0, 0.60] |
| `wacc_override` | None | resulting WACC < 0.06 → warn "WACC floor suggestion", clamp not applied silently |
| `terminal_growth` | `min(0.025, risk_free − 0.0025)` | |
| `exit_ebitda_multiple` | Damodaran industry EV/EBITDA | missing → 12; clamp [6, 25] |
| `terminal_method`, `mid_year`, `sbc_treatment` | gordon, True, expense | |

Defaults are computed once per company load, returned in `/companies/{ticker}`. They are *suggestions*; every derived number records its source in `default_provenance: dict[field, str]` (e.g. `"3y CAGR 12.1%, TTM yoy 18.4%"`) shown as tooltip.

## 4. Reverse DCF (`reverse.py`)
- Variables (one at a time, others held at current `Assumptions`): `growth_y1` (shifts `revenue_growth_y1`; `growth_end` unchanged), `ebit_margin_target`, `wacc` (sets `wacc_override`), `terminal_growth`.
- Objective: `f(x) = value_per_share(x) − price`. Requires price.
- Bounds: growth_y1 [−0.20, 0.60]; margin_target [−0.10, 0.60]; wacc [max(g+0.005, 0.03), 0.25]; terminal_growth [−0.02, min(rf, wacc−0.005)] (Gordon only; skipped with `reason="n/a for exit multiple"` otherwise).
- Method: evaluate `f` on a 201-point grid in **one array call** (§2.3); find the sign change closest to the current value; refine with 50 bisection iterations (scalar calls, ~µs each). Value is monotonic in all four variables in the normal region, so no fancy optimiser (no scipy dependency).
- No sign change → `solved=false`, `reason` ∈ {"price above value at upper bound", "price below value at lower bound"}.
- Output per variable: `{solved, implied, current, reason}`; UI shows "Market price implies year-1 growth of 18.2% (your assumption 12.0%)".

## 5. Sensitivity (`sensitivity.py`)
- `AxisSpec = {param, center|None, step, n}`; `param ∈ {wacc, terminal_growth, revenue_growth_y1, ebit_margin_target, exit_ebitda_multiple}`; `center` default = current value (WACC: effective wacc); `n` odd, 3..15.
- Default grid (UI): x = `wacc`, center ± 4 steps of 0.005 (n=9); y = `terminal_growth`, center ± 3 steps of 0.0025 (n=7); if `terminal_method=exit_multiple`, y = `exit_ebitda_multiple`, step 1.0, n=7.
- Implementation: cartesian product → `ParamArrays` with (n_x·n_y,) arrays → single `dcf_core` call. `wacc` axis sets `wacc_override`.
- Invalid cells (WACC−g < 0.005 or g > rf, Gordon) → `null`.
- Output shape: `values[y_index][x_index]` (row = y, column = x), `upside` same shape = `value/price − 1`.

## 6. API (`app/api/`)
Errors: 404 unknown ticker; 422 validation (pydantic detail with field loc); 202 `{status:"loading"}` while first fetch runs (client polls every 1.5 s); 503 data source failure with message.

### 6.1 `GET /api/companies/{ticker}`
```json
{
  "status": "ready",
  "ticker": "AAPL", "name": "Apple Inc.", "sector": "Technology", "industry": "Consumer Electronics",
  "sector_model": "fcff", "as_of": "2026-11-19",
  "price": 227.40, "price_history": [["2021-11-19", 118.2], ["2021-11-22", 119.1]],   // weekly close, 5y
  "history": [   // last 5 FY + TTM, $M
    {"label":"FY2024","revenue":391035,"ebit_margin":0.315,"fcff":99584,"capex_pct":0.024,"da_pct":0.029}
  ],
  "data_quality": [{"field":"nwc","severity":"warn","msg":"working-capital tags fell back to ..."}],
  "default_assumptions": {"bear": {"...": 0}, "base": {"...": 0}, "bull": {"...": 0}},
  "default_provenance": {"revenue_growth_y1": "3y CAGR 4.1%, TTM yoy 6.0%"},
  "scenario_values": {"bear": 142.3, "base": 201.8, "bull": 268.0, "blended": 203.5},
  "limits": {"revenue_growth_y1": [-0.3, 0.6], "terminal_growth": [-0.02, 0.06], "min_wacc_spread": 0.005}
}
```
Unsupported sector: `{"status":"unsupported","reason":"REIT"}`.

### 6.2 `POST /api/companies/{ticker}/valuation?reverse=true`
Request: `{"assumptions": { ...full Assumptions... }}`. Response: `ValuationResult` (abridged):
```json
{
  "ticker":"AAPL","wacc":0.0912,"terminal_growth":0.025,"terminal_method":"gordon",
  "forecast":[{"year_index":1,"fiscal_year":2025,"revenue":410000,"growth":0.048,"ebit_margin":0.31,
    "ebit":127100,"taxes":19065,"nopat":108035,"da":11890,"capex":9840,"delta_nwc":950,
    "sbc_addback":0,"fcff":109135,"discount_period":0.5,"discount_factor":0.9567,"pv_fcff":104407}],
  "sum_pv_fcff":812000,
  "terminal":{"method":"gordon","tv_gordon":2950000,"tv_exit":2800000,"tv_used":2950000,
    "implied_exit_multiple":22.4,"implied_growth":0.021,"pv_tv":1330000,"tv_share_of_ev":0.62},
  "enterprise_value":2142000,
  "bridge":{"debt":106000,"leases":11000,"minorities":0,"preferred":0,"cash_and_investments":156000,"net_adjustments":39000},
  "equity_value":2181000,"diluted_shares":15200,"value_per_share":143.5,
  "price":227.4,"upside":-0.369,"margin_of_safety":-0.585,
  "reverse":{"revenue_growth_y1":{"solved":true,"implied":0.142,"current":0.048,"reason":null}, "...":{}},
  "warnings":[]
}
```
(numbers illustrative.) Target latency < 50 ms.

### 6.3 `POST /api/companies/{ticker}/sensitivity`
Request:
```json
{"assumptions":{ "...": 0 },
 "x":{"param":"wacc","center":null,"step":0.005,"n":9},
 "y":{"param":"terminal_growth","center":null,"step":0.0025,"n":7}}
```
Response:
```json
{"x":{"param":"wacc","values":[0.0712,0.0762,"..."]},
 "y":{"param":"terminal_growth","values":[0.0175,0.02,"..."]},
 "values":[[185.2,170.1,"..."],[null,"..."]],      // [y][x], $ per share
 "upside":[[-0.19,-0.25,"..."]],
 "price":227.4, "base_cell":[3,4]}                 // [y_idx, x_idx] of current assumptions
```

## 7. Frontend (`web/`)

### 7.1 Component tree
```
App (router: / , /c/:ticker)
├─ SearchPage: TickerSearch (GET /tickers/search, debounced 200ms), RecentTickers (localStorage)
└─ CompanyPage
   ├─ DataStatus (loading poll / unsupported / quality flags banner)
   ├─ CompanyHeader: price, ScenarioChips(bear|base|bull + blended), ValueTile (value, upside, MoS)
   └─ Tabs: Overview | DCF | (Relative, Monte Carlo, Financials = disabled placeholders)
      ├─ OverviewTab: PriceValueChart, ScenarioStrip
      └─ DCFTab
         ├─ AssumptionPanel
         │   ├─ ScenarioPicker (3 buttons + "Reset")
         │   ├─ Section[Growth]: SliderField growth_y1, growth_end, horizon
         │   ├─ Section[Margins & reinvestment]: margin_start/target, converge_years, tax, da, capex, nwc, sbc + sbc_treatment toggle
         │   ├─ Section[Discount rate]: WaccSummary (computed), wacc_override toggle, rf, beta, erp, premium, kd, debt_weight
         │   └─ Section[Terminal]: method toggle, terminal_growth | exit_multiple, mid_year toggle
         ├─ ValuationSummary: EV→Equity bridge table, TV share bar (amber >75%)
         ├─ ForecastTable (3 hist + N forecast columns)
         ├─ ReverseDcfCard
         └─ SensitivityHeatmap
```
`SliderField` = label + `<input type=range>` + numeric `<input>` + provenance tooltip + "default" marker + reset-to-default icon; min/max from `limits`; stores decimals, displays percent.

### 7.2 State
- **zustand** store `useAssumptions`: `{ticker, defaults: ScenarioSet, scenario: 'bear'|'base'|'bull'|'custom', assumptions, set(field,value), applyScenario(name), reset()}`. Editing any field sets `scenario='custom'`.
- **TanStack Query** for server state: `['company',ticker]` (staleTime 1h), `['valuation',ticker,hash(debounced)]`, `['sensitivity',ticker,hash(debounced)]`.
- Constraint handling: sliders for `terminal_growth` get `max = min(rf, wacc−0.005)` computed locally from `limits` (UI hint only; server is authoritative). 422 responses show inline field errors and keep the last good result.

### 7.3 Debounce and stale responses
- `debounced = useDebouncedValue(assumptions, 150)` for valuation, 300 ms for sensitivity. Slider `onChange` updates store immediately (thumb/number stay responsive); fetch fires only on the debounced value.
- Query fn passes `signal` (TanStack aborts superseded requests; FastAPI ignores the disconnect). Because the query key contains the debounced assumptions, a late response for an old key can never overwrite the current one; `placeholderData: keepPreviousData` keeps the old numbers on screen (dimmed 60% opacity while `isFetching`) to avoid flicker.
- Reverse DCF is requested with `?reverse=true` on every valuation call (cheap); `?reverse=false` available if latency > 50 ms (Q5).

### 7.4 Views
- **Header**: price, base/bear/bull per-share values from `scenario_values` (static per load), live value tile from current valuation, upside colored (green ≥ +15%, red ≤ −15%, neutral between; thresholds constants).
- **ForecastTable**: rows = Revenue, growth %, EBIT, EBIT margin, taxes, NOPAT, D&A, Capex, ΔNWC, (SBC add-back if on), FCFF, discount factor, PV. Columns: 3 historical FY (muted, from `history`) | Y1..YN | Terminal (N+1, no PV). Sticky first column; horizontal scroll on mobile. Numbers in $M with thousands separators; negatives red.
- **ValuationSummary**: ΣPV(FCFF), PV(TV), EV, − debt, − leases, − minorities/preferred, + cash, equity, ÷ shares, value/share. TV share bar plus implied exit multiple / implied g (labelled ≈).
- **ReverseDcfCard**: four rows (growth_y1, margin_target, WACC, g): market-implied vs current, delta with arrows; unsolved shows reason.
- **Heatmap and chart**: §7.5.

### 7.5 ECharts specs
**PriceValueChart** (Overview + top of DCF):
- `xAxis: time`, `yAxis: value` ($, scale:true). Series 1: `line` price (5y weekly), no symbols, `areaStyle` 8% opacity.
- Series 2: `line` empty data with `markLine` horizontal lines at base value (solid, label "Base $201.8"), bear and bull (dashed); live-assumption value is a 4th line (accent colour, "Your DCF $X").
- `markArea` between bear and bull across x-range, 6% opacity.
- Tooltip `axis`; legend off (labels on lines). Dark/light colors read from CSS variables via a `useChartTheme()` hook.

**SensitivityHeatmap**:
- `series: heatmap` data `[xIdx, yIdx, value, upside]`, `xAxis: category` (WACC %, 1 dp), `yAxis: category` (g %, 2 dp, ascending bottom→top).
- `visualMap: continuous`, dimension = upside (index 3), min −0.5, max +0.5, diverging red→neutral→green centered at 0 (price); `show:false`, legend as small colour bar.
- `label: show`, formatter `$value` (0 dp); null cells rendered blank/grey (`itemStyle` grey).
- Base cell highlighted with 2 px border via a per-item `itemStyle`. Click on a cell sets `wacc_override` and `terminal_growth` in the store (nice-to-have, Q6).
- Tooltip: "WACC 9.0%, g 2.5% → $143.5 (−37%)".

**TV/EV composition** (optional small stacked bar in ValuationSummary): two segments (ΣPV FCFF, PV TV).

### 7.6 Wireframe (DCF tab, desktop ≥1100px; mobile stacks panel above results)
```
┌──────────────────────────────────────────────────────────────────────────────┐
│ AAPL  Apple Inc.     Price $227.40   [Bear $142][Base $202][Bull $268]       │
│                      DCF value $201.8   Upside -11%   MoS -13%   ⚠ TV 78%     │
├──────────────────────────────────────────────────────────────────────────────┤
│ [Overview] [DCF] [Relative] [Monte Carlo] [Financials]                        │
├────────────────────────┬─────────────────────────────────────────────────────┤
│ ASSUMPTIONS            │  Price vs value (5y)                                │
│ (Bear)(Base)(Bull)Reset│  ┌───────────────────────────────────────────────┐  │
│ ▾ Growth               │  │ ╱╲__╱╲  price   ----- bull                    │  │
│  Rev growth Y1 [12.0%] │  │      ╲╱ ──────── base / your DCF              │  │
│  ──●────────           │  │         ----- bear                            │  │
│  Growth Y10  [2.5%]    │  └───────────────────────────────────────────────┘  │
│ ▾ Margins & reinvest   │  EV bridge: ΣPV FCFF 812k | PV TV 1.33M | EV 2.14M  │
│  EBIT margin tgt[31%]  │             -debt -leases +cash = Equity 2.18M      │
│  Tax [16%] Capex [2.4%]│             ÷ 15.2B shares = $143.5   TV ███▒ 62%   │
│  D&A [2.9%] NWC [5%]   ├─────────────────────────────────────────────────────┤
│  SBC (•)expense ( )add │  Forecast        FY22 FY23 FY24 │ Y1  Y2 ... Y10 T  │
│ ▾ Discount rate        │  Revenue         ...             │                  │
│  WACC 9.1% (computed)  │  EBIT margin / NOPAT / D&A / Capex / ΔNWC / FCFF / PV│
│  [ ] override  rf β ERP├─────────────────────────────────────────────────────┤
│ ▾ Terminal             │  Reverse DCF: price implies growth Y1 14.2% (yours 12%)│
│  (•)Gordon ( )Exit     │  margin 38%  | WACC 7.1% | g 3.4%                     │
│  g [2.5%]  [x] mid-year├─────────────────────────────────────────────────────┤
│                        │  Sensitivity WACC × g   (heatmap 9×7, base cell boxed)│
└────────────────────────┴─────────────────────────────────────────────────────┘
```
(Layout follows Alpha Spread's DCF page: summary on top, assumptions beside operating-model table; not copied.)

## 8. Test plan

### 8.1 Golden test (hand-calculated, `tests/engine/test_dcf_golden.py`)
Inputs (units $M): Rev_0 = 1000, N = 5, growth 10% flat (`growth_y1 = growth_end = 0.10`), margin 20% flat (start = target), tax 25%, D&A 5%, capex 6% (start = end), `nwc_pct_delta_rev` 10%, `sbc_treatment=expense`, WACC override 10%, g 3%, `risk_free` 4%, end-year discounting (`mid_year=False`), Gordon. Bridge: debt 200, leases 50, minorities 0, preferred 0, cash 150, diluted shares 100.

Yearly (Rev_t = 1000·1.1^t; EBIT = 0.2·Rev; NOPAT = 0.15·Rev; FCFF = 0.15R + 0.05R − 0.06R − 0.1·ΔR = 0.14R − 0.1ΔR):

| t | Rev | EBIT | NOPAT | D&A | Capex | ΔNWC | FCFF | DF | PV |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 1100.000 | 220.000 | 165.000 | 55.000 | 66.000 | 10.000 | 144.000 | 0.909091 | 130.9091 |
| 2 | 1210.000 | 242.000 | 181.500 | 60.500 | 72.600 | 11.000 | 158.400 | 0.826446 | 130.9091 |
| 3 | 1331.000 | 266.200 | 199.650 | 66.550 | 79.860 | 12.100 | 174.240 | 0.751315 | 130.9091 |
| 4 | 1464.100 | 292.820 | 219.615 | 73.205 | 87.846 | 13.310 | 191.664 | 0.683013 | 130.9091 |
| 5 | 1610.510 | 322.102 | 241.577 | 80.526 | 96.631 | 14.641 | 210.830 | 0.620921 | 130.9091 |

(FCFF grows at exactly WACC so every PV is equal: ΣPV = 5 × 130.9091 = **654.5455**. Use that as a sanity check.)

Terminal (Gordon): Rev_6 = 1610.51·1.03 = 1658.8253; NOPAT_6 = 0.15·1658.8253 = 248.8238; D&A_6 = 82.9413; capex_6 = max(6%,5%)·Rev_6 = 99.5295; ΔNWC_6 = 0.1·(1658.8253−1610.51) = 4.8315; FCFF_6 = 248.8238 + 82.9413 − 99.5295 − 4.8315 = **227.4040**.
TV_N = 227.4040/(0.10−0.03) = **3248.6287**; PV_TV = 3248.6287·0.620921 = **2017.1429**; EV = 654.5455 + 2017.1429 = **2671.6883**; TV share = **75.50%** (→ warning "TV share > 75%").
Equity = 2671.6883 − 200 − 50 − 0 − 0 + 150 = **2571.6883**; per share = **$25.7169**.

Variants on the same inputs (assert to 4 dp, `rel=1e-9` on engine vs hand constants):
- **Mid-year** (`mid_year=True`): ΣPV = 654.5455·1.1^0.5 = **686.4931**; TV_N = 3248.6287·1.1^0.5 = **3407.1906**; PV_TV = 3407.1906·0.620921 = **2115.5973**; EV = **2802.0903**; equity = EV − 100 = 2702.0903; per share = **$27.0209**.
- **Exit multiple** 10× (end-year): EBITDA_5 = 322.102 + 80.5255 = 402.6275; TV_N = **4026.275**; PV_TV = **2500.0000** (4026.275·0.620921); EV = **3154.5455**; per share = **$30.5455**. Cross-reports: implied exit multiple of Gordon TV = 3248.6287/402.6275 = **8.0686×**; implied g of exit TV = (4026.275·0.10 − 210.8304)/(4026.275 + 210.8304) = **4.527%**.
- **SBC add-back** with `sbc_pct_rev = 0.02`: FCFF_t += 0.02·Rev_t; assert per-share rises by exactly the PV of the add-backs ΣPV(0.02·Rev_t) + PV(0.02·Rev_6/(WACC−g)).
- **Fade**: growth_y1 = 0.10, growth_end = 0.03, N=5 → growth path [0.10, 0.0825, 0.065, 0.0475, 0.03]; assert Rev_5 = 1000·1.10·1.0825·1.065·1.0475·1.03 = 1368.2 (compute precisely in test; 4 dp).
- **Margin ramp**: start 0.10, target 0.20, K=5 → margins [0.12,0.14,0.16,0.18,0.20].

### 8.2 Property tests (hypothesis, seeded)
- Value strictly increasing in `revenue_growth_y1`, `ebit_margin_target`, `terminal_growth`, `exit_ebitda_multiple`; strictly decreasing in WACC, `tax_rate`, `capex_pct_rev_*` (positive-EBIT region).
- Mid-year value ≥ end-year value when FCFF > 0.
- `terminal.tv_share_of_ev` ∈ [0,1] when all FCFF > 0.
- Array/scalar equivalence: `dcf_core` over n random param sets equals n scalar `value()` calls (rel 1e-12).
- Validation: any `wacc − g < 0.005` or `g > rf` (Gordon) raises; round-trip `Assumptions.model_validate(a.model_dump()) == a`.
- Reverse: `value(solve_reverse(var).implied)` ≈ price (abs $0.01) for all four variables on random feasible cases; unsolvable returns `solved=false`.
- Sensitivity: centre cell equals `value()` result; shape (n_y, n_x); invalid cells are `null`.
- Defaults: on 3 fixture `Fundamentals` (stable grower, hyper-grower, loss-maker) all derived assumptions pass `Assumptions` validation and clamps.

### 8.3 API and UI tests
- FastAPI TestClient: company/valuation/sensitivity happy path, 422 on `wacc<=g`, 404, loading state.
- Vitest: debounce hook, store scenario switching (`custom` on edit), slider bounds from `limits`.
- Playwright smoke (optional): load fixture ticker, drag slider, value tile updates, no console errors.

## 9. Task breakdown and acceptance criteria
| # | Task | Acceptance |
|---|---|---|
| T1 | `schemas.py`: `Assumptions`, `ValuationResult`, validators | Constraint tests pass; JSON schema exported; invalid combos → 422 |
| T2 | `inputs.py` + `dcf.py` (`dcf_core`, `value`) | Golden test (all variants) matches §8.1; array==scalar property passes |
| T3 | `defaults.py` (derive + scenarios) | 3 fixture companies produce valid assumptions with provenance; bear < base < bull value on each |
| T4 | `reverse.py` | Round-trip property passes; unsolved reasons correct; <20 ms for all 4 variables |
| T5 | `sensitivity.py` | Centre cell == `value()`; 9×7 grid in <20 ms |
| T6 | API routes (company, valuation, sensitivity) + loading/error handling | TestClient suite passes; `/docs` shows schemas; valuation p95 < 50 ms locally |
| T7 | Web scaffold: store, query hooks, debounce, theme hook | Rapid slider drag → ≤ 1 request per 150 ms burst, never an out-of-order render (Vitest + manual) |
| T8 | AssumptionPanel + SliderField + scenario picker | All §1.1 fields editable; bounds from `limits`; reset-to-default works |
| T9 | Header, ValuationSummary, ForecastTable, ReverseDcfCard | Numbers match API payload exactly; no valuation math in TS |
| T10 | PriceValueChart + SensitivityHeatmap | Match §7.5; base cell boxed; dark/light OK |
| T11 | Search page + CompanyPage shell + data-quality banner | Search → company in ≤2 clicks; loading/unsupported states render |
| T12 | Manual check on 5 tickers (e.g. AAPL, MSFT, KO, NVDA, a loss-maker) | No NaN/crash; sane defaults; TV-share warnings shown; findings logged in roadmap |
Order: T1 → T2 → (T3, T4, T5 parallel) → T6 → T7 → (T8, T9, T10) → T11 → T12. Tick Phase 2 boxes in `roadmap/todo.md` as each lands.

## 10. Open questions
- **Q1** Exact `Fundamentals` field names/units (and whether minorities, preferred, RSU/option counts, pretax income, working-capital items are available); reconcile with phase-1 spec.
- **Q2** Diluted share count: treasury-method inputs (options strike/count, RSUs) are not in `companyfacts` reliably; is "latest diluted weighted-average" an acceptable v1 fallback?
- **Q3** Tax treatment of negative EBIT / NOLs: v1 uses zero tax on losses, no NOL asset.
- **Q4** Terminal-year normalisation (capex ≥ D&A, same margin) vs ROIC-based reinvestment (`g/ROIC`): is the simple rule acceptable for v1?
- **Q5** Always compute reverse DCF on every slider tick, or on demand? (Cost expected ~ms; confirm in T4.)
- **Q6** Heatmap click-to-apply and editable blend weights: include now or defer?
- **Q7** Default exit multiple source: Damodaran industry EV/EBITDA vs company's own historical median (needs Phase 3 point-in-time multiples).
- **Q8** Scenario delta sizes (§1.2) are arbitrary; calibrate against history volatility in Phase 4.
- **Q9** Leases: treated as debt, but then operating lease cost sits inside EBIT (double-count risk); consider adding back lease interest or excluding leases from the bridge.
- **Q10** Alpha Spread layout not fetched during writing; wireframe is from the existing docs plus general knowledge of their DCF page.

## 11. Implementation notes (backend, 2026-11-20)
Built: `app/engine/{schemas,inputs,dcf,reverse,sensitivity,defaults}.py`, `app/api/routes.py`; tests in `tests/engine/` (golden §8.1 matches to 1e-3 or better) and `tests/test_api.py`. Measured on live AAPL: first company load 1.5 s, valuation (with reverse DCF) ~19 ms, sensitivity ~7 ms.

Deviations from the spec:
- **No 202 "loading" state:** the company endpoint is synchronous (a few seconds on first load); the UI shows a spinner.
- **Company payload:** `history[].fcf` (cash-flow FCF, not FCFF) replaces `fcff`; `data_quality` combines data-layer flags (warn/critical only) and default-derivation notes. Search endpoint is `GET /api/tickers/search?q=`.
- **`ValuationResult.forecast_terminal`** (year N+1 normalised row) added for the forecast table; `reverse` is a dict keyed by variable.
- **Leases (ADR 009):** subtracted in the bridge; default EBIT margins add back lease liability x cost of debt as lease interest (noted as `lease_interest_approx`).
- **Shares (ADR 007):** latest quarterly weighted-average diluted shares; cover-page count only as fallback (warning).
- **Financials/REITs:** `status: "unsupported"` with a reason (financials until Phase 5).
- **Scenario ordering for loss-makers:** a business whose margin never turns positive destroys value as it grows, so bear > bull can occur. The default margin rule (target within +/-5 pt of today's margin) cannot make a loss-maker profitable; the user must set the target margin. Test asserts ordering for profitable companies only.
- **Known data caveat:** long-term marketable securities (AAPL, MSFT) are not in cash, so equity value is understated for them (phase-1 open question 4; ~$80-100B for AAPL).
- **Damodaran CSVs absent:** ERP defaults to 4.5% and exit multiple to 12x, both flagged.
- AAPL live defaults: g1 9.3% (0.6 x 5y CAGR 5.5% + 0.4 x TTM yoy 15.1%), EBIT margin 33%, WACC 9.8%, base value $159 vs price $349; the market-implied year-1 growth is 30%.
