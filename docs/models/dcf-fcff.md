# FCFF DCF (non-financials)

## Forecast (explicit period: 10 years, user-adjustable 5–10)
- Revenue_t = Revenue_{t-1} × (1 + g_t). Growth fades linearly from year-1 to terminal growth by default.
- EBIT margin path (start → target by year N).
- NOPAT = EBIT × (1 − tax).
- FCFF = NOPAT + D&A − Capex − ΔNWC. Capex and D&A as % of revenue; NWC as % of Δrevenue.
- **SBC is treated as a real cost** (not added back) by default; toggle available.

## Discounting
- WACC = E/V·Ke + D/V·Kd(1−t). Ke = rf + β·ERP (+ optional size/specific premium). Defaults: rf from FRED, ERP from Damodaran, β regression vs SPY (shrunk toward 1 or industry beta). User can override WACC directly.
- Mid-year convention toggle.

## Terminal value
- Gordon growth: TV = FCFF_{N+1} / (WACC − g), g ≤ rf. Or exit multiple (EV/EBITDA). Report both and the implied one from the other.
- Always display **TV share of EV**.

## Bridge to per-share
EV − debt − leases − minorities − preferred + cash & investments = equity; ÷ diluted shares (treasury-method for options, RSUs).

## Reverse DCF
Solve (root-find) the single assumption (e.g. growth, margin or WACC) that makes value = market price.

## Scenarios
Bear/base/bull = named assumption sets; blended value = weighted by user probabilities.

## Defaults for cyclical industries (placeholders)
Flagged by SIC (`defaults.CYCLICAL_SIC`: oil/mining, chemicals, refining, metals, semis and equipment, storage, autos, shipping).
- Growth: multi-year CAGR only, single-year growth ignored, capped at **15%** (`CYCLICAL_GROWTH_CAP`, placeholder).
- Target margin: median of all fiscal-year margins (through-cycle). When today's margin is >10 pt away, base = midpoint (assumption), bear = through-cycle, bull = current minus 5 pt (peak) or the through-cycle level (trough).
- A peak margin falls to target over **3 years** (`CYCLICAL_PEAK_CONVERGE`, placeholder) instead of 5.
- Profitable cyclical with loss years in history: target floored at the loss-maker placeholder (10%).
All numbers above are judgement, labelled as such in the UI provenance; none is calibrated against outcomes (backtest idea: roadmap/ideas.md).
- Terminal-stage WACC = WACC + `terminal_wacc_delta` (<= 0, beta reversion to 1.0 at maturity, see default-assumptions 6d); growth can be held at year-1 level for `growth_hold_years` before the linear fade.
