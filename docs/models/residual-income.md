# Residual Income (financials) – phase 5

Code: `app/engine/residual_income.py` (core, value, reverse, sensitivity), `ri_defaults.py` (defaults, scenarios, base), `ri_montecarlo.py` (MC; `montecarlo.run` dispatches on `RIAssumptions`). Spec: [phase-5-residual-income](../specs/phase-5-residual-income.md), contract: [phase-5-contract](../specs/phase-5-contract.md).

## Why
For banks/lenders (and fintechs like SOFI) debt and deposits are operating inputs, so FCFF, WACC and net-debt subtraction are meaningless. Value equity directly from book value and returns on it. Only core tags are inputs (equity, net income to common, diluted shares, goodwill/intangibles, dividends, buybacks); bank-specific series are display only.

## Math (per share, N = horizon, default 10)
- BV_0 = tangible or total common equity / diluted shares (`use_tangible`).
- ROE_t fades linearly from `roe_start` (t=1) to `roe_end` (t=N).
- RI_t = (ROE_t − Ke) · BV_{t−1}; clean surplus BV_t = BV_{t−1} · (1 + ROE_t · (1 − payout)). Residual income is on opening book, so no mid-year convention.
- Terminal: RI_{N+1} = (ROE_end − Ke) · BV_N; TV_N = RI_{N+1} / (1 + Ke − ω(1 + g)). At ω = 1 this is RI_{N+1} / (Ke − g). ω < 1 makes excess returns decay by ω each year while book grows at g (ω = 0: a single further year of RI).
- Value = BV_0 + Σ RI_t / (1+Ke)^t + TV_N / (1+Ke)^N.
- Ke = rf + β · ERP, explicit. Constraints: Ke − g ≥ 1 pt (else NaN in the core, validation error in `RIAssumptions`), g ≤ rf.
- Invariants (tested): ω = 1 and ROE = Ke ⇒ value = BV_0; value increases in ROE, decreases in Ke.

## API of the engine
- `RIAssumptions` (pydantic, limits in `RI_LIMITS`), `RIBase`, `RIResult`/`RIRow`.
- `ri_core(bv0, RIParams, detail=False)`: vectorised; every `RIParams` field is a scalar or an (n,) array.
- `ri_value(base, a, reverse=True)`, `reverse_ri(base, a)` (keys `roe_end`, `cost_of_equity`; grid + bisection as `reverse.py`), `ri_sensitivity(base, a, x, y)` (default Ke × roe_end 9×7; axes may be any of `cost_of_equity, roe_end, roe_start, terminal_growth, payout`; returns the existing `SensitivityGrid`).
- `ri_montecarlo.run(base, a, n, seed, cfg=None, breakeven=True)` -> `MCResult`. Variables roe_start, roe_end, cost_of_equity, terminal_growth, payout; same Gaussian copula and rejection sampling (`montecarlo.sample` now takes `valid`/`pin`), tornado, and breakevens (= `reverse_ri`).
- `derive_ri_assumptions(fin, macro, price, shares_m)`, `ri_scenarios(base, anchors=None)`, `ri_base_from_financials(fin, price, splits=())`.

## Defaults (judgement values are marked)
- Basis: tangible if (equity − tangible equity) / equity > 20% of the latest period, else total. ROE is computed on the same basis, on average book (opening and closing).
- `roe_start` = clamp(median of last 3 FY ROE, 0–40%). `roe_end` = clamp(0.5·roe_start + 0.5·(Ke + 2 pt), 0–40%) (the 0.5 weight is a judgement).
- Loss-makers (median ROE ≤ 0 or no history; SOFI-like): `roe_start` = TTM net income / average book (capped at 10%), `roe_end` = **PLACEHOLDER 10%** over 10 years, flagged in provenance and data-quality notes.
- `payout` = median of (dividends + buybacks) / NI over the last 3 profitable FY, clamped 0–0.95; 50% placeholder if no history.
- g = min(2.5%, rf − 0.25%), ω = 1.
- Scenarios: bear (−2 pt ROE, +1 pt Ke), bull (+2 pt ROE, −0.5 pt Ke); `anchors` override roe_end absolutely.

## Limits
- `splits` in `ri_base_from_financials` is accepted but unused (FinPeriod carries no share-count basis date).
- Persistence ω is a manual input; no default decay.
- Cross-checks (P/TBV vs ROTCE, DDM), CET1 payout constraint, loan-book ROE build, insurers: backlog.
