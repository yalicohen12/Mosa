# 08 – Valuation engine review (quant + code)

> **Tracking issue:** [#206](https://github.com/yalicohen12/Mosa/issues/206) lists every GitHub issue from this plan. Overall sequencing: [00-master-plan.md](00-master-plan.md).

**TL;DR**
1. **P0 bug:** `defaults.py:102` treats *any* company with a target EBIT margin below 10% as "loss-making" and forces a 10% target. Costco, Walmart, Kroger, McKesson and airlines get 2–3x their fair value by default (synthetic 3.5%-margin retailer: $158.59 vs $60.76).
2. **P1 bugs:** reverse DCF and the sensitivity heatmap move terminal `g` without moving the growth-fade end point, but `value()` and Monte Carlo do move it. The four engines give different numbers for the same inputs (a reverse-solved `g`, plugged back in, misses the price by 3.5%). Long-term securities now sit in `cash_and_investments`, which corrupts the NWC default (very likely; needs a check against `app/data`). `±inf`/`NaN` can reach the JSON encoder and cause HTTP 500s.
3. **Biggest method gap:** the terminal year grows for free. Capex is floored at D&A, so net reinvestment is only ΔNWC, and the implied return on new capital is 35% in the golden case and negative (infinite) for AAPL-like inputs. Add a ROIC-consistent terminal value, `FCFF = NOPAT·(1 − g/RONIC)`.
4. **Bridge gaps (capital structure):** the engine has no treasury-method dilution or preferred stock, uses book value for minorities, ignores equity investments and pensions, and adds back SBC without dilution. Loss-makers are worst hit, because their diluted share count excludes anti-dilutive awards.
5. **Next capabilities:** a value decomposition (EPV + growth value), editable scenario probabilities and an MC scenario mixture, MC widths calibrated from history (not fixed constants), a multi-stage fade, NOLs, DDM/owner earnings as cross-checks, and a reverse DCF for the exit multiple and the market-implied competitive-advantage period.

Scope: `app/engine/*` (dcf, defaults, inputs, montecarlo, relative, reverse, schemas, sensitivity), `tests/engine/*`, `docs/models/*`, `docs/specs/phase-2/3/5`, `docs/architecture/engine.md`, `decisions.md`. Every bug below was reproduced with throwaway scripts (stubbed `app.data`, because `app/data` is missing from git), using the golden-test fixture `BASE`/`A()` from `tests/engine/test_dcf_golden.py` unless stated.

---

## 1. Confirmed bugs

| ID | Sev | Where | Summary |
|---|---|---|---|
| B1 | P0 | `app/engine/defaults.py:102-106` | Every company whose target margin is below 10% gets the 10% "loss-maker" placeholder |
| B2 | P1 | `app/engine/reverse.py:23-30`, `sensitivity.py:34-37` | Moving `g` leaves `growth_end` fixed; `value()`/MC move both |
| B3 | P1 | `app/engine/sensitivity.py:35-37` | A revenue-growth axis does nothing when `growth_path` is set (flat row) |
| B4 | P1 (verify) | `app/engine/defaults.py:144` | NWC subtracts `cash_and_investments`, which now includes non-current securities |
| B5 | P1 | `app/engine/dcf.py:104-110`, `montecarlo.py:149-152` | `inf`/`NaN` reach the response; Starlette `allow_nan=False` turns them into a 500 |
| B6 | P2 | `app/engine/dcf.py:106` | `implied_exit_multiple` is shown as a number when EBITDA_N ≤ 0 (e.g. 34.9x on negative EBITDA) |
| B7 | P2 | `app/engine/inputs.py:55` | `ev_fcf` divides EV by levered FCF (CFO − capex, after interest); the docs say EV/FCFF |
| B8 | P3 | `app/engine/reverse.py:57-58` | "No solution" reason assumes value rises with the variable; it is wrong for WACC |
| B9 | P3 | `app/engine/defaults.py:175-185` | WACC/g fix-up is dead code: `Assumptions(...)` validates first and raises |
| B10 | P3 | `app/engine/defaults.py:154` | `industry_beta` fallback would use Damodaran's *unlevered* beta without relevering |

### B1 – low-margin businesses get a 10% margin target (P0)
`defaults.py:102`: `if target < LOSS_MAKER_TARGET:` fires on the *target*, not on "has no profitable history". Any company whose median margin is below 10% (grocers, big-box retail, distributors, airlines, contract manufacturers, auto OEMs) is relabelled loss-making. Its target becomes 10% over 10 years, with a provenance string telling the user the company is loss-making.

Repro (synthetic, 6 FY at a constant 3.5% EBIT margin, 5% growth, rf 4.5%, β 0.9):
```
hist margin 3.5%: target=10.0% converge=10  prov="PLACEHOLDER 10%: company is loss-making ..."
hist margin 8.0%: target=10.0% converge=10
hist margin 12.0%: target=12.0% converge=5
value with forced target 158.59  vs  history-based target 60.76   (2.6x)
```
**Fix:** apply the placeholder only when the company has no profitable history: `max(hist) <= 0`, or the TTM margin and the median are both ≤ 0. Otherwise keep the history-based target. Add `("thin", 0.03, 0.035)` to the parametrised test in `tests/engine/test_defaults.py` and assert `target ≈ 0.035`.

### B2 – the four engines disagree on terminal growth (P1)
When `revenue_growth_end is None`, the fade ends at `terminal_growth` (`dcf.py:39`). `value()` honours this. MC honours it too (`montecarlo.py:72-73` sets `growth_end = x`). `reverse._with` (`reverse.py:30`) and `sensitivity` (`sensitivity.py:34`) only set `p.g`. Repro (`A(horizon_years=10, revenue_growth_end=None, terminal_growth=0.02)`):
```
reverse: price 26.00 -> implied g 3.03%;  value() at g=3.03% = 26.90  (3.5% off the price it was solved for)
heatmap cell g=1.25%: 22.96;  value() at g=1.25% = 22.44
```
The MC breakeven panel (`montecarlo.py:170` calls `solve_all`) inherits the error. Existing tests miss it because `A()` pins `revenue_growth_end=0.10`.
**Fix:** one helper, `apply_overrides(a, p, {field: array}) -> ParamArrays`, in `dcf.py`, shared by reverse, sensitivity and MC `_apply`. It owns the coupling rules (g → growth_end when None; growth_y1 → shift growth_path; wacc → wacc; capex → start/end shape). Add a property test: for every variable, `value(a with x)` equals `dcf_core(apply_overrides(a, x))`.

### B3 – a growth axis is dead when a custom path is set (P1)
`sensitivity.py:35-37` sets `growth_y1`, but `dcf.py:66` prefers `growth_path`. With `growth_path=[.2,.15,.1,.05,.03]` and x = `revenue_growth_y1`, every cell in the row is `28.0713`. Reverse returns "n/a with a custom growth path", while MC shifts the path. **Fix:** the B2 helper shifts the path by `x − a.revenue_growth_y1`, the same rule MC uses.

### B4 – NWC default polluted by long-term securities (P1, verify against `app/data`)
Normaliser v7 (commit 62ec32d) counts non-current marketable securities as cash-like, so `cash_and_investments` now includes them. `defaults.py:144` computes `current_assets − cash_and_investments − (current_liabilities − debt_current)`, which subtracts a *non-current* balance from current assets. Repro with an AAPL-like run-down of LT securities (130 → 90B) over flat working capital: `nwc_pct_delta_rev = 0.40` (the clamp ceiling) vs `−0.09` without securities. At 0.40, 40% of every incremental revenue dollar is consumed. **Fix:** subtract only `cash + short_term_investments` (current items). Keep LT securities in the bridge only.

### B5 – non-finite floats turn into HTTP 500 (P1)
- `dcf.py:106`: `tv_g / ebitda_N` is `-inf` when EBITDA_N = 0 (e.g. margin −5%, D&A 5%). `value()` only filters `NaN` (`np.isnan(inf)` is False), so `model_dump(mode="json")` emits `-inf` and `json.dumps(..., allow_nan=False)` raises. Verified.
- `montecarlo.py:149-152`: if `vals` is constant (e.g. `revenue_ttm = 0`), `spearmanr` gives `NaN`. `tot = sum(...)` is NaN, `NaN or 1.0` stays NaN, and every `variance_share` is NaN. Verified.
- `dcf.py:104`: `tv_share = pv_tv/ev` has no guard for `ev ≈ 0`.

**Fix:** a single `_finite(x) -> float | None` used for every optional output. In MC, `np.nan_to_num(r)` before `tot`, and `tot = tot if tot > 0 else 1`. Tests: EBITDA_N = 0, revenue 0, n = 500.

### B6 – meaningless implied multiple (P2)
With negative EBITDA_N and a negative Gordon TV, `implied_exit_multiple` is +34.85x (`margin −20% → −10%`). Return `None` when `ebitda_N <= 0` or `tv_g <= 0`. Do the same for `implied_growth` when `fcffN <= 0`.

### B7 – EV/FCF mixes levered and unlevered (P2)
`inputs.py:55` uses `c.fcf` (= CFO − capex per phase-1 spec §3, after interest) under an EV numerator. `relative-valuation.md` and phase-3 promise EV/FCFF. For a levered company the multiple is overstated by roughly `interest·(1−t)/FCF`. **Fix:** use `FCFF ≈ CFO + interest·(1−t) − capex`, or rename the multiple to P/FCF with `mcap` as the numerator (simpler, honest).

### B8 – misleading no-solution text (P3)
`reverse.py:57`: when every grid value is below price, the reason is "price above value at upper bound", even for WACC, where value peaks at the *lower* bound. It is shown verbatim in `Results.tsx:137` and `MonteCarlo.tsx:210`. **Fix:** report the bound where `|f|` is smallest, e.g. "price is above value even at WACC = 3.0%".

### B9 / B10 – latent (P3)
- `defaults.py:175` builds `Assumptions(...)`, whose `_cross` validator raises before the `wacc − g < MIN_SPREAD` fix-up on line 183 can run. Move the fix-up before construction (compute WACC from the parts first). It is unreachable at current limits, but it would surface as a 422 on `/companies/{t}` if limits change.
- `defaults.py:154` falls back to `macro.industry_beta`. The phase-1 spec (`industry: ... beta (unlevered)`) says that value is unlevered. Relever before using it: `β_L = β_U·(1 + (1−t)·D/E)`. `routes.py` never sets it today, so wiring the Damodaran CSVs will silently understate β for levered companies.

---

## 2. Docs ↔ code divergences

| Doc says | Code does | Action |
|---|---|---|
| `dcf-fcff.md`: diluted shares via treasury method | latest weighted-average diluted (ADR 007) | keep ADR, update model doc; build C2 |
| `dcf-fcff.md`: "blended value = weighted by user probabilities" | fixed 25/50/25 (`routes.py:21`) | C5 |
| `monte-carlo.md`: lognormal; widths "from history"; growth "start and fade" sampled as an autocorrelated path | normal/triangular only; constant widths (`montecarlo.py:22-28`); one y1 shift | C6/C7; mark the gaps in the doc now |
| `engine.md`: `value(fundamentals, …)`, `monte_carlo(...)`; `sensitivity.py` does the tornado | `value(base: BaseInputs, …)`, `montecarlo.run`; tornado lives in `montecarlo.py` | fix the doc |
| `engine.md`: "property tests (monotonic in growth, decreasing in WACC)" | none exist | M12 |
| phase-2 §3: Kd = TTM interest / mean(debt, 2 FY) | mean of 3 FY + TTM (`defaults.py:49-50`) | pick one; doc or code |
| phase-2 §1.1: `margin_converge_years` default `min(5, horizon)` | 10 for loss-makers; changing the horizon to 5 in the UI then fails validation (`schemas.py:66`) with a 422 | clamp in the store or the validator |
| `relative-valuation.md`: EV/FCFF | EV / levered FCF | B7 |

---

## 3. Methodology improvements

<a id="m1"></a>
### M1 – ROIC-consistent terminal value (P1, M)
Today (`dcf.py:90`): `FCFF_{N+1} = NOPAT + D&A − max(capex_end, da_end) − nwc·ΔRev`. Net reinvestment is at most ΔNWC, so growth `g` is assumed with almost no investment. Golden case: reinvestment rate 8.6%, implied RONIC = g/RR = **34.8%**. With AAPL-like inputs (capex = D&A, negative NWC intensity) net reinvestment is negative, FCFF_T > NOPAT_T and the implied RONIC is negative (i.e. infinite). Against RONIC = WACC (10%) the terminal FCFF is 251 vs 174, so **TV is overstated by 44%**.

Design:
```
terminal_mode: "normalised" | "value_driver"      (Assumptions, default "value_driver" after a validation pass)
ronic: float | None   # None = WACC  (no excess return on new capital in perpetuity); LIMITS (0.0, 0.60)
FCFF_{N+1} = NOPAT_{N+1} · (1 − g / RONIC)
```
Always report `implied_ronic = g·NOPAT_{N+1} / (capex_T − DA_T + ΔNWC_T)` in `TerminalInfo`. Warn when it is above 3×WACC or negative. UI: one "Return on new capital (terminal)" slider next to g, defaulting to WACC, with a hint that above WACC assumes a durable moat. Keep "normalised" for continuity and for golden tests.

### M2 – exact implied growth from the exit multiple (P3, S)
`dcf.py:110` uses FCFF_N. Golden exit case: approximation 4.27% vs exact 4.06%, a 21 bp gap that can flip the "g ≤ rf" check. FCFF_{N+1} is linear in g, so `TV_x/half = (a + b·g)/(w − g)` solves in closed form: `g = (T·w − a)/(T + b)`, where `a` and `b` are the g-free and g-linear parts of `fcffT`. Drop the "≈".

### M3 – capital structure bridge (P1, M)
| Item | Today | Proposed |
|---|---|---|
| Shares | latest weighted-avg diluted (`inputs.py:32`) | basic (cover-page `dei:EntityCommonStockSharesOutstanding`, latest) + RSUs + treasury-method options at current price. Loss-makers report diluted = basic (awards are anti-dilutive), so RIVN/SNAP are understated today (C2) |
| Preferred | hard-coded 0 (`inputs.py:43`) | `PreferredStockValue` (+ `TemporaryEquityCarryingAmount` for redeemable) |
| Minorities | book NCI | book × company P/B as a toggle (book understates NCI in high-ROE subsidiaries) |
| Equity investments | missing | `+ EquityMethodInvestments` (non-operating; equity-method income is inside EBIT for some filers, so flag it) |
| Pensions | missing | `− after-tax underfunding` (`DefinedBenefitPlanFundedStatusOfPlan`, negative = deficit) × (1 − t) |
| Operating cash | all cash added | optional `− 2% of revenue` operating cash (toggle; default off, but shown in the bridge) |

Extend `Bridge` with `equity_investments`, `pension_deficit`, `operating_cash`, `options_dilution` so the waterfall stays explicit.

### M4 – SBC add-back mode is internally inconsistent (P2, S)
`dcf.py:79` adds SBC back and `inputs.py` keeps today's share count, so the mode double-counts in the investor's favour. The exit-multiple TV also ignores the add-back (`dcf.py:95`). Options: (a) in addback mode grow shares by `sbc_t / price_t` with `price_t = value_t` approximated by current price × (1+Ke)^t, i.e. a dilution schedule. (b) Remove the mode and show "SBC as % of FCFF" instead. Recommend (a) with a visible "dilution: x% p.a." line; until then add a warning when `sbc_treatment == "addback"`.

### M5 – tax converges to marginal (P2, S)
`tax_rate` is a 3y effective rate clamped to 10–28% and applied forever. Add `tax_rate_terminal` (default 0.25 = 21% federal + state), linearly converged over the horizon like D&A. Low-tax companies (credits, foreign mix) otherwise compound a temporary advantage into the TV. Kd after tax should use the marginal rate too.

### M6 – Monte Carlo distributions (P2, M)
- `np.clip` at `min/max` (`montecarlo.py:55`) creates point masses. Truncate by sampling `u` inside `[F(min), F(max)]` instead: `u' = F(min) + u·(F(max) − F(min))`, then apply the ppf. The copula is preserved and there are no spikes.
- Add `lognormal` (doc promises it) for `exit_ebitda_multiple` and `capex_pct_rev`. Both are positive and right-skewed. Parametrise by median and the sd of the log.
- Sample growth as a path: add `revenue_growth_end` (or "fade speed") as a variable with ρ≈0.5 to y1, so "growth stays high" and "growth collapses" both appear. Today a single y1 shift fades away by year N.
- Default correlations: add margin↔capex (−0.2) and wacc↔growth (≈ −0.2, macro regime). Show the realised correlation matrix in the result.
- `expected_return = mean/price − 1` (`montecarlo.py:167`) is expected *upside*, not a return. Rename it in the UI.
- Pinned leftovers after 8 rounds (`montecarlo.py:112-116`) are silent. Add a warning with their count.

### M7 – reverse DCF root handling (P2, S)
`reverse.py:59` picks the sign change nearest the current value and discards the others. Return `roots: list[float]` and flag `multiple_roots`. Non-monotonic cases arise with negative NOPAT (higher growth destroys value: the loss-maker repro is monotonically *decreasing* in growth, from −5.5 at −20% to −32.2 at 60%). Also allow WACC below `g + 0.005` for exit-multiple valuations (the bound is only needed for Gordon).

### M8 – discount rate inputs (P2, M)
- **Beta:** show the regression's standard error and R² (`BetaResult` has `r2`, `n_obs`). Offer a bottom-up beta (Damodaran industry unlevered, relevered at the company's D/E; see B10) and a 50/50 blend. Blume shrinkage toward 1 is fine as the default.
- **Kd:** `interest / avg debt` is noisy (refinancing, capitalised interest) and is then clamped to [rf+0.5, rf+6]. Add Damodaran's synthetic rating from interest coverage (EBIT/interest → spread table), shown next to the historical figure.
- **ERP:** with no Damodaran file the default is 4.5%. Compute an implied ERP monthly from S&P 500 earnings/dividend+buyback yield (yfinance `^GSPC` + a static payout assumption) so the free-data path still tracks the market.
- **Weights:** `debt_weight` caps at 60% with leases included. Fine, but show D/E in the WACC tooltip.

### M9 – lease consistency (P3, S)
The ADR 009 add-back is lease liability × Kd, added to EBIT. That flows into `EBITDA_N` (`dcf.py:95`), which the exit multiple then multiplies. Default multiples (12x, or Damodaran industry) are not lease-adjusted on the same basis, and leases are subtracted in the bridge. Either compute EBITDA for the exit TV *before* the add-back, or document that the multiple must be lease-inclusive (EV incl. leases / EBITDA + lease interest).

### M10 – scenarios (P2, S)
`scenarios()` (`defaults.py:191-207`) sets `wacc_override` on bear/bull, so editing β in the bear case does nothing. The deltas hit only y1 growth, which fades out by year N. Proposed: express scenarios as deltas on the *path* (shift every year by `dg·(1 − (t−1)/N)`, so the effect reaches year N/2) and keep WACC components live (use `specific_premium ± 1pt` instead of an override).

### M11 – defaults sanity (P3, S)
- `defaults.py:43` filters out years with missing revenue, so a "5y CAGR" can silently span more years. Use period end dates for the exponent.
- `defaults.py:68`: a negative revenue ratio makes `**(1/5)` return a Python complex number, and `_clamp` then raises `TypeError`. Guard `ratio > 0`.
- Margin target is "median within ±5pt of start". For cyclicals (energy, semis) use a 7–10y mid-cycle median when available, with a provenance note.

### M12 – tests (P1, S)
- Property tests (hypothesis): value ↑ in growth (positive-margin region), ↓ in WACC, ↑ in margin; array path == scalar path for every `ParamArrays` field; reverse round-trip with `revenue_growth_end=None` and with `growth_path` (B2/B3); heatmap centre == value for exit method too.
- A golden test for the terminal value-driver formula (M1) and for the bridge items (M3).
- Fuzz `value()` / `run()` over LIMITS corners and assert `json.dumps(..., allow_nan=False)` succeeds (B5).

---

## 4. New model capabilities

| ID | Capability | Prio | Effort | Where |
|---|---|---|---|---|
| C1 | Value decomposition: EPV (no-growth) + growth value; "how much growth am I paying for" | P1 | S | `engine/epv.py`, Overview tab |
| C2 | Treasury-stock dilution + preferred (M3) | P1 | M | `inputs.py`, data tags |
| C3 | NOL carryforwards | P2 | S | `dcf.py` tax step |
| C4 | Multi-stage fade (explicit → fade → terminal) | P2 | M | `dcf.py`, `Assumptions` |
| C5 | Editable scenario probabilities + scenario-mixture MC | P1 | S | `ScenarioSet`, `routes.py:21`, MC |
| C6 | MC widths calibrated from history (+ forecast-error backtest) | P1 | M | `montecarlo.default_config` |
| C7 | Lognormal/truncated distributions, growth-path variable (M6) | P2 | S | `montecarlo.py` |
| C8 | Reverse DCF: exit multiple, implied competitive-advantage period, 2-D iso-price line | P2 | S | `reverse.py` |
| C9 | DDM / FCFE and owner-earnings cross-checks | P3 | M | `engine/ddm.py` |
| C10 | ROIC/economic-profit view per forecast year | P2 | S | `ForecastRow` |

### C1 – EPV and growth value
```
NOPAT_norm = Rev_TTM × median(EBIT margin, 5–7y) × (1 − t_marginal)
           + (D&A − maintenance capex) × (1 − t)        # maint capex ≈ D&A by default
EPV_firm   = NOPAT_norm / WACC
EPV/share  = (EPV_firm − debt − leases − minorities − preferred + cash) / shares
growth value/share = DCF value − EPV/share;   price-implied growth premium = price − EPV/share
```
This fits the margin-of-safety tagline directly: "At $227 you pay $95 for today's earnings power and $132 for growth." Overview tab, stacked bar: EPV | growth value | price marker. API: add `epv` to `ValuationResult` (`{epv_firm, epv_per_share, growth_value_per_share, nopat_norm}`).

### C2 – treasury-stock dilution
`diluted = basic + RSU_unvested + Σ_tranche options·max(0, 1 − K/P)`. Tags: `ShareBasedCompensationArrangementByShareBasedPaymentAwardOptionsOutstandingNumber`, `…OptionsOutstandingWeightedAverageExercisePrice`, `…EquityInstrumentsOtherThanOptionsNonvestedNumber`. With only the weighted-average strike, treat options as a single tranche (flag `options_single_tranche`). Fall back to ADR 007. Convertibles: if-converted when the price is above the conversion price (later).

### C3 – NOLs
```
nol_0 = DeferredTaxAssetsOperatingLossCarryforwards / t   (tax-effected DTA → gross NOL; flag the approximation)
taxable_t = max(EBIT_t, 0); use_t = min(nol_{t-1}, 0.8·taxable_t)   # post-2017 80% limit
taxes_t = (taxable_t − use_t)·t;  nol_t = nol_{t-1} − use_t + max(−EBIT_t, 0)
```
It is not vectorised over a running state, but N ≤ 10, so a loop over t (not over draws) keeps MC vectorised. This resolves ADR 008's backlog note; turnaround names (RIVN, SNAP) gain real value.

### C4 – multi-stage fade
`stage2_years` M (0–15). Stage 1: explicit N years as today. Stage 2: growth fades linearly from `g_N` to `g`, the margin is held, and reinvestment follows `g_t / RONIC_t`, with RONIC fading from the stage-1 implied ROIC to the terminal RONIC. TV at N+M. This is the right home for high-growth names currently clamped at 30%/10y (NVDA) without heroic terminal values. The output table gets a collapsed "stage 2" block.

### C5 – scenario probabilities and mixture MC
`ScenarioSet.weights: {bear, base, bull}` (sum 1, each 0–1), sent from the UI's scenario picker. `scenario_values.blended` uses them. MC option `mode: "single" | "mixture"`: draw the scenario index by weight, then the distributions around that scenario's assumptions. The result is a multimodal histogram where the bear mode is visible. Cheap: three `dcf_core` batches concatenated.

### C6 – calibrated MC widths
Today: growth sd 4pt, margin 10%, WACC 1pt, g 0.5pt, all constants. Proposed defaults from `Fundamentals`:
- growth sd = `clamp(stdev(annual revenue growth, ≤10y) × 0.7, 0.02, 0.15)`, shrunk toward a size-bucket base rate (large caps: ~6pt);
- margin sd = `clamp(stdev(EBIT margin, ≤10y), 0.01, 0.10)`;
- capex sd = stdev of capex/revenue;
- WACC sd from the β standard error: `sd_β × ERP` combined with ±0.5pt ERP uncertainty.

Provenance strings go in `MCVariable` (new `source` field). Later, tie in the backtest idea from `ideas.md`. Replay `derive_assumptions` at each past 10-K and measure realised-minus-forecast 3y revenue CAGR and margin across the covered universe. That gives empirical forecast-error sds per horizon, which become the widths. This is the honest answer to "how wrong can I be".

### C8 – more reverse solves
- `exit_ebitda_multiple` (exit method has no reverse today).
- **Market-implied competitive-advantage period:** hold growth/margins, extend the horizon (needs C4's stage 2) until value = price. This is Mauboussin's "expectations investing" output and reads well: "the price assumes 14 years of above-cost-of-capital growth".
- 2-D iso-price curve: from a growth × margin grid (one `dcf_core` call, 41×41), extract the contour where value = price. ECharts line overlay on the heatmap.

### C9 – DDM / owner earnings (cross-checks only)
- Two-stage DDM on DPS + buybacks (total payout yield), Ke from CAPM. Useful for KO/PG and as the phase-5 cross-check for banks.
- Owner earnings = NI + D&A − maintenance capex − SBC, with maintenance capex via Greenwald: `capex − (PP&E/Sales)·ΔSales`. Shown as a football-field bar, not blended.

### C10 – ROIC per forecast year
`invested_capital_t = IC_0 + Σ(capex − D&A + ΔNWC)`, `ROIC_t = NOPAT_t / IC_{t−1}`. `IC_0` = net PP&E + NWC + intangibles from the balance sheet. Show ROIC vs WACC per year in the forecast table: it immediately shows assumption sets that imply 80% ROIC.

---

## 5. Phasing

| Phase | Items | Why first |
|---|---|---|
| 1 (week 1) | B1, B2/B3 (shared override helper), B5, B6, B8, M12 tests | correctness: defaults and solves are wrong today |
| 2 (week 2) | B4 (after checking `app/data`), B7, M1 + implied RONIC, M2, M4 warning, C1 EPV | terminal value is ~60–80% of value; EPV gives the tagline a number |
| 3 (weeks 3–4) | C2 dilution + preferred, M3 bridge items, C3 NOLs, M5 tax | needs data-layer tags (coordinate with app/data owner) |
| 4 (weeks 5–6) | C5 scenario weights/mixture, C6 calibrated widths, M6/C7 distributions, M10 scenarios | MC credibility |
| 5 (later) | C4 multi-stage, C8 reverse extras, C9, C10, M8 discount-rate inputs, M9 | depth |

## 6. Issue index
The 23 issues (tracking issue [#206](https://github.com/yalicohen12/Mosa/issues/206)) are each mapping to an ID above: B1, B2+B3, B4, B5+B6, B7, B8–B10 + M11 (one robustness issue), M1, M2, M3/C2, M4, M5, M6/C7, M7, M10, M12, C1, C3, C4, C5, C6, C8, C10, and docs sync (section 2). M8 (discount-rate inputs), M9 (lease/exit-multiple consistency) and C9 (DDM/owner earnings) are deliberately left as plan-only items until phases 1–3 land.
