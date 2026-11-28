# FCFF DCF (non-financials)

## Forecast (explicit period: 10 years, user-adjustable 5–10)
- Revenue_t = Revenue_{t-1} × (1 + g_t). Growth fades linearly from year-1 to terminal growth by default.
- EBIT margin path (start → target by year N).
- NOPAT = EBIT × (1 − tax).
- FCFF = NOPAT + D&A − Capex − ΔNWC. Capex and D&A as % of revenue; NWC as % of Δrevenue.
- **SBC is treated as a real cost** (not added back) by default; toggle available.

## Discounting
- WACC = E/V·Ke + D/V·Kd(1−t). Ke = rf + β·ERP (+ optional size/specific premium). Defaults: rf from FRED, ERP from Damodaran, β = 2/3 own Blume-adjusted regression vs SPY + 1/3 industry unlevered beta relevered at market D/E, Kd = rf + default spread of the synthetic rating implied by interest coverage (ADR 026). User can override WACC directly.
- Mid-year convention toggle.

## Terminal value
- Gordon growth: TV = FCFF_{N+1} / (WACC − g), g ≤ rf. Or exit multiple (EV/EBITDA). Report both and the implied one from the other.
- Always display **TV share of EV**.

## Bridge to per-share
EV − debt − leases − minorities − preferred − pension deficit × (1 − tax) + cash & investments + equity-method investments + non-traded investments × (1 − 21%) = equity; ÷ diluted shares (latest weighted-average diluted count, ADR 007; treasury method deferred, ADR 024).

- **Preferred**: `PreferredStockValue` (permanent equity). Redeemable preferred in temporary equity is already counted with redeemable NCI.
- **Equity-method investments** (`EquityMethodInvestments`) are added at book. Their income is excluded from EBIT (derived EBIT strips it, and reported operating income omits it), so the stake would otherwise go unvalued.
- **Non-traded investments**: `EquitySecuritiesWithoutReadilyDeterminableFairValueAmount` (every filer; disjoint from equity-method stakes by accounting definition), plus `AvailableForSaleSecuritiesDebtSecurities` only for tickers hand-checked in `app/data/overrides.py` (`DEBT_SECURITIES_OUTSIDE_CASH`), and only from the date checked (AMZN: 2025-09-30; its 2017-18 filings use the tag for securities already in cash), because for most filers that tag overlaps cash and short-term securities. Counted at carrying value x (1 - 21%): the tax rate is an assumption and cost basis is not used. Long-term investment totals are not counted (they include assets offset by liabilities the bridge ignores).
- **Pension and retiree medical**: the net liability recognised on the balance sheet is deducted after tax, because contributions are tax-deductible when paid. It is computed as noncurrent pension + OPEB liabilities (combined tag first, else the sum of the components, else `PostemploymentBenefitsLiabilityNoncurrent`), minus overfunded plan assets (`DefinedBenefitPlanAssetsForPlanBenefitsNoncurrent`), with `DefinedBenefitPlanFundedStatusOfPlan` as the fallback. A surplus is not added. These items are usually reported only in the 10-K, so the TTM bridge uses the latest fiscal year's value when the quarter omits them.

## Reverse DCF
Solve (root-find) the single assumption (e.g. growth, margin or WACC) that makes value = market price.

## Scenarios
Bear/base/bull = named assumption sets (operating assumptions only: WACC and terminal growth are the same in all three); blended value = weighted by user probabilities.

## Defaults for cyclical industries (placeholders)
Flagged by SIC (`defaults.CYCLICAL_SIC`: oil/mining, chemicals, refining, metals, semis and equipment, storage, autos, shipping).
- Growth: multi-year CAGR only, single-year growth ignored, capped at **15%** (`CYCLICAL_GROWTH_CAP`, placeholder).
- Target margin: median of all fiscal-year margins (through-cycle). When today's margin is >10 pt away, base = midpoint (assumption), bear = through-cycle, bull = current minus 5 pt (peak) or the through-cycle level (trough).
- A peak margin falls to target over **3 years** (`CYCLICAL_PEAK_CONVERGE`, placeholder) instead of 5.
- Profitable cyclical with loss years in history: target floored at the loss-maker placeholder (10%).
All numbers above are judgement, labelled as such in the UI provenance; none is calibrated against outcomes (backtest idea: roadmap/ideas.md).
- Terminal-stage WACC = WACC + `terminal_wacc_delta` (beta reversion to 1.0 at maturity, from either side, +-5 pts, see default-assumptions 6d); growth can be held at year-1 level for `growth_hold_years` before the linear fade.
