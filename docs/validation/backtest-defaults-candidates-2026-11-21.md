# Default-rule candidates: outside-view anchors (#17, 2026-11-21)

Question: does anchoring the company-specific defaults to an outside view (the base rate of similar companies) make the model's value/price rank stocks better? Method as in [backtest-method.md](backtest-method.md): 188 large US non-financials, year-end as-of dates 2014-2020, point-in-time filings, prices and rates. Run with `python scripts/backtest_candidates.py <candidate> <dir> --mc 300` on the defaults as of dev `3f7cf8b` (synthetic-rating cost of debt, calibrated Monte Carlo).

Base rates come from the SEC frames universe and use only observations that ended at least a year before each as-of date, so no candidate sees the future. Peer group: same revenue size bucket and 2-digit SIC when that has 30+ observations, else the size bucket.

| Rule | Median value/price | 1y IC (t) | 3y IC (t) | 5y IC (t) | 3y skill | Negative values | Price inside bear-bull at 3y |
|---|---|---|---|---|---|---|---|
| Shipped defaults (baseline) | 0.97 | −0.030 (−0.67) | −0.034 (−0.58) | −0.038 (−0.73) | −0.314 | 85 | 48% |
| Year-1 growth 50/50 with base-rate growth | 0.95 | −0.030 (−0.62) | −0.038 (−0.65) | −0.043 (−0.78) | −0.308 | 77 | 50% |
| Target margin 50/50 with base-rate margin | 0.96 | −0.031 (−0.60) | −0.037 (−0.58) | −0.029 (−0.50) | −0.358 | 67 | 47% |
| Both, 50/50 | 0.94 | −0.043 (−0.78) | −0.058 (−0.81) | −0.042 (−0.66) | −0.359 | 56 | 48% |
| Both, base rate only | 0.86 | −0.036 (−0.66) | −0.070 (−0.92) | −0.038 (−0.58) | −0.439 | 64 | 40% |

IC = mean across the 7 as-of dates of the Spearman correlation between log(value/price) and forward total return minus SPY; t across dates.

## Findings

- **No candidate improves the ranking.** Every IC stays negative and within noise (|t| < 1). The criterion set in #17 (a positive, significant IC) is not met, so **no default changes ship**.
- Anchors do reduce **negative values** (85 → 56 with both at 50/50), mostly by pulling trough-margin cyclicals toward their industry, but that comes with worse Monte Carlo skill (−0.31 → −0.36) and no ranking gain.
- Replacing company inputs with the base rate outright moves the level away from price (median 0.86) and narrows the bear-bull band's hit rate to 40%: the company's own history carries information the base rate lacks.
- Together with the earlier experiments on #17 (growth shrunk toward 4%, TTM margin), the evidence points away from growth and margin anchors as the source of the missing signal. Remaining candidates worth testing: sector-specific corrections for the Energy and Materials level bias, and the ROIC/reinvestment consistency check (#118) used as a filter rather than an input.
