# Monte Carlo width calibration (issue #89)

The point-in-time backtest ([backtest-2026-11-21.md](backtest-2026-11-21.md)) found the Monte Carlo overconfident. 40% of company-years got P(value > price) below 10% or above 90%. Yet the share that beat SPY stayed between 33% and 50% in every probability bin. The fixed widths were judgement guesses: ±4 pt on year-1 growth and ±10% of the level on the margin target. This note replaces them for growth and margin with widths measured from how wrong the default assumptions actually were. Code: `calibrated_widths` in `app/engine/montecarlo.py`, `history_vol` in `app/engine/inputs.py`. Decision: ADR 023.

## Method

Same sample and point-in-time rules as the backtest: 188 large caps, as-of year-ends 2014–2020, fundamentals filed by the as-of date only.

1. For each observation, compare the default assumptions with what happened, using the company's later 10-Ks:
   - **5-year revenue**: log(realised revenue in fiscal year L+5 / the model's forecast revenue for year 5). This is the value-relevant growth error, since the DCF compounds growth along a fading path.
   - **Margin**: the realised EBIT margin averaged over years L+3..L+5, minus the model's forecast margin for the same years.
2. Measure each company's own history at the as-of date: the population sd of its annual revenue growth and of its annual EBIT margin over the reported years (at least 3 points).
3. Check that history predicts error size. Spearman correlation of |error| with history sd: 0.31 for 5-year revenue, 0.36 for margin.
4. Fit the robust sd (1.4826 × MAD) of the errors in history quartiles, as a line in history sd:

| quartile of history sd | 5y log-revenue error sd | margin error sd |
|---|---|---|
| 1 (calm) | 0.24 at sd(g) 0.04 | 0.030 at sd(m) 0.007 |
| 2 | 0.25 at 0.07 | 0.037 at 0.020 |
| 3 | 0.35 at 0.12 | 0.049 at 0.037 |
| 4 (volatile) | 0.54 at 0.24 | 0.089 at 0.087 |

The fitted lines:
- Revenue: sd(5y log revenue) = 0.15 + 1.6 × sd(annual growth); pooled 0.32 when the history is too short.
- Margin: sd(margin) = 0.025 + 0.75 × sd(annual margin); pooled 0.046.

The engine draws year-1 growth, so the 5-year revenue sd is converted into a year-1 sd by dividing by the path's sensitivity, d log(revenue in year 5) / d(year-1 growth). That is the sum of the fade weights: about 3.9 for a 10-year fade with no hold, 2.5 for a 5-year one, and 5 for a custom path, which a draw shifts in full. Clamps: growth sd 2–15 pt, margin sd 2–12 pt.

WACC (±1 pt), terminal growth (±0.5 pt), exit multiple and capex widths are unchanged. Their realised errors can't be observed this way.

## Result

The two runs used the same code, sample and seed; only the widths differ. "Before" is identical to [backtest-2026-11-21.md](backtest-2026-11-21.md); "after" is [backtest-2026-11-21-calibrated.md](backtest-2026-11-21-calibrated.md).

| | before | after |
|---|---|---|
| Share of P(value > price) below 10% or above 90% | 40.0% | 17.3% |
| Brier, 1y / 3y / 5y | 0.365 / 0.379 / 0.367 | 0.316 / 0.324 / 0.311 |
| Skill vs base rate, 1y / 3y / 5y | −0.48 / −0.55 / −0.60 | −0.28 / −0.33 / −0.35 |
| Rank IC, base value | unchanged (Monte Carlo does not move the base value) | |

## What this does not fix

Skill is still negative because the base value has no ranking signal in this sample (IC ≈ 0, see the backtest findings). P(value > price) can't be informative about beating the market until the value is. Narrower or wider widths only move the probabilities toward or away from 50%. The outcome is also a proxy: P measures value against price, not relative return.

Errors are fat-tailed: the plain sd is about twice the robust sd. Normal draws sized on the robust sd describe the middle of the distribution well and understate the tails. The UI's percentile bands should be read as "typical", not "worst case".

The fit used the same sample it is evaluated on. Each line has only two parameters and the slopes are stable across quartiles, so overfitting risk is low. Refit when the backtest sample grows.
