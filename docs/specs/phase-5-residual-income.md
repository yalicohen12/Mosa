# Phase 5 – Residual income for financials (spec)

Status: draft 2026-11-20. Scope: banks, lenders, fintechs (JPM, BAC, SCHW, SOFI, COF…). Insurers, REITs stay out (backlog).
Model background: [residual-income](../models/residual-income.md).

## 1. Principle: minimal v1
Probe of EDGAR for SOFI and JPM: the **core** tags exist for both (StockholdersEquity, NetIncomeLoss / ...AvailableToCommon, diluted shares, Goodwill, IntangibleAssetsNet, PreferredStockValue, PaymentsForRepurchaseOfCommonStock). The **bank-specific** ones (loans, provisions, NII, deposits) are patchy (SOFI provisions: 2 rows). So the valuation uses only core tags; bank-specific series are optional display/diagnostics, never inputs. This avoids a tag-mapping project blocking the model.

## 2. Data layer
Add `financials` block to `Fundamentals` (only when `sector_model == "residual_income"`), per period (FY, quarters, TTM), reusing normalize.py period machinery:
- `equity_common` = StockholdersEquity − PreferredStockValue (− NCI)
- `tangible_equity` = equity_common − Goodwill − IntangibleAssetsNet
- `net_income_common` (fallback chain: ...AvailableToCommon → NetIncomeLoss − preferred dividends → NetIncomeLoss)
- `diluted_shares`, `buybacks`, `dividends_common` (PaymentsOfDividendsCommonStock)
- optional: `nii`, `provision`, `deposits`, `loans` (null when missing; never fatal)
Quality flags: `ri_no_ni`, `ri_equity_negative`, `ri_few_years` (<3 FY of ROE).
NORMALIZER_VERSION bump (→7). Tests with fixtures for JPM-like and SOFI-like shapes.

## 3. Engine (`app/engine/residual_income.py`)
Same shape as `dcf.py`: a vectorised `ri_core(...)` reused by value, sensitivity, Monte Carlo.

Per share, N = 10 years:
- BV_0 = tangible or total common equity / diluted shares (toggle `use_tangible`, default tangible if goodwill+intangibles > 20% of equity, else total).
- ROE_t fades linearly from `roe_start` to `roe_end` (sustainable). Residual income RI_t = (ROE_t − Ke) × BV_{t−1}.
- BV_t = BV_{t−1} × (1 + ROE_t × (1 − payout_t)) (clean surplus). `payout` = (dividends + buybacks)/NI, default from history clamped [0, 0.95]; for growers payout is the lever that sets BV growth.
- Terminal: RI_{N+1} = (ROE_end − Ke) × BV_N, TV = RI_{N+1}/(Ke − g), `g` ≤ rf. Optional persistence factor ω (default 1.0; <1 means excess returns decay).
- Value/share = BV_0 + Σ PV(RI_t) + PV(TV). Mid-year not used (RI on opening book).
- Ke = rf + β·ERP via existing macro/beta modules. No debt, no WACC.
- Guards: Ke − g ≥ 1pt, NaN for invalid cells (same convention as dcf_core).

Defaults (`derive_assumptions` analogue): roe_start = clamp(median of last 3 FY ROE on average equity, 0–25%); roe_end = clamp(blend of roe_start and Ke + 2pt, …); loss-makers (SOFI-like): placeholder roe_start from TTM annualised, ramp to 10% flagged PLACEHOLDER, as for FCFF loss-makers. Scenarios bear/base/bull shift roe_end and Ke.

Reverse RI: solve roe_end (and Ke) for the market price, reusing `reverse.py` grid + bisection.
Sensitivity: Ke × roe_end heatmap (default axes), g × payout optional.

## 4. API
Routes already branch on `sector_model`. Replace the `unsupported` stub for `residual_income` with a real payload: `/company` (meta + financials history: BV, ROE, ROTCE, payout), `/valuation`, `/sensitivity`, `/montecarlo/*` accept an `Assumptions` variant keyed by `model: "fcff" | "ri"`. Discriminated pydantic union; LIMITS per model. `/relative` for financials: P/E, P/B, P/TBV only (no EV-based multiples); peers restricted to `sector_model == "residual_income"`.

## 5. Monte Carlo
Variables: roe_start, roe_end, Ke (via beta/ERP or direct), terminal g, payout. Same copula, constraints (Ke−g ≥ 1pt, g ≤ rf), outputs and tornado; `montecarlo.py` dispatches on model.

## 6. Frontend
- Assumption panel variant: ROE start/end, payout, Ke, g, tangible toggle; scenario presets.
- Results: price vs value, BV/ROE history chart, RI forecast table (BV, ROE, RI, PV), P/TBV vs ROTCE scatter versus peers.
- Reuse sensitivity heatmap, MC tab, football field (bars: RI, P/B, P/TBV, P/E, 52w).
- Remove the "planned" unsupported banner for financials.

## 7. Tests / acceptance
- Golden RI: hand-computed 3-year example; ω=1, ROE=Ke ⇒ value == BV_0 (no excess return); monotonic in ROE.
- Normalize fixtures: JPM, SOFI, SCHW real-shaped data (no network).
- API tests for JPM/SOFI payloads (no NaN), MC percentile ordering.
- Live smoke: JPM, BAC, SCHW, SOFI return finite values; JPM within a plausible band of P/TBV-implied.

## 8. Work split (parallelisable)
1. Data: financials normalization + tests (agent A).
2. Engine: ri_core, defaults, reverse, sensitivity, MC dispatch + tests (agent B, against a stub Fundamentals contract from §2).
3. API union + routing (me, after 1–2 interfaces fixed).
4. Frontend variant (agent C, against fixtures).

## 9. Out of scope / follow-ups
Insurers, REIT FFO, CET1/regulatory-capital constraint on payout, loan-book driven ROE build (NII, NIM, credit cost), DDM cross-check.
