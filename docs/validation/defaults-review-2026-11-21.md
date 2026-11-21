# Defaults review against the backtest (issue #17)

Question: do the shipped defaults need a "v3" rule change? Sample and method as in [backtest-method.md](backtest-method.md): 188 companies, 1,200 valued observations, as-of 2014-12-31 .. 2020-12-31, reran with the current code (`--mc 0`, values only; the baseline reproduces the published `kd-synthetic` run exactly).

## Acceptance criteria
- **Level**: pooled median base value / price is **0.97** (rule: 0.8-1.25). Met; the level fix came from ADR 026 (synthetic-rating cost of debt) and ADR 027 (value-driver terminal: reinvestment = g / ROIC, the issue's first candidate).
- **Residual bias, documented** (below).
- Golden and property tests: unchanged and passing.

## Candidate tested: margin persistence
The target EBIT margin for non-cyclicals is the median of the last 5 fiscal-year margins and TTM, kept within 5 points of TTM, i.e. full reversion toward the 5-year median. Operating margins are persistent, so the candidate moves the target toward TTM by a persistence share p (target = TTM + (median - TTM) x (1 - p)). Economic reason: the issue's "structurally improving firms" case; no ticker was looked at.

| p | median value/price | 1y IC (t) | 3y IC (t) | 5y IC (t) |
|---|---|---|---|---|
| 0 (shipped) | 0.968 | -0.030 (-0.67) | -0.034 (-0.58) | -0.038 (-0.73) |
| 0.5 | 0.982 | -0.024 (-0.47) | -0.033 (-0.55) | -0.037 (-0.64) |
| 1 (target = TTM) | 0.995 | -0.013 (-0.25) | -0.019 (-0.32) | -0.029 (-0.48) |

The level moves 3 points and every IC stays within noise (|t| < 0.8, 7 dates). **No change adopted**: the evidence does not separate the variants, and shifting the default on a difference this small would be tuning to the sample. The rule stays; the finding stays here.

Not retested: the slower high-ROIC fade (ADR 027's terminal ROIC already addresses the same economics) and exit-multiple variants.

## Residual bias (documented, not fixed)
Sector medians of value/price: Communication 1.9, Consumer discretionary 1.2, Industrials 1.0, Technology 1.0, Utilities 0.9, Staples 0.9, Health care 0.8, Materials 0.8, Energy 0.6. The commodity and health-care shortfall and the communication excess are sector effects over 2014-2020 (the oil collapse, cyclical-peak margins, subscription-model growth). A screener ranking across sectors inherits this, so compare within sector.

The model has **no measurable ranking skill** (mean IC about -0.03, t < 1) and its P(value > price) is overconfident ([calibration](../research/calibration.md)). Defaults are good at the level, not at picking winners; the app should keep presenting ranges, not calls.

## Follow-ups
- Rerun the calibration study after any default change (`scripts/calibration_study.py`).
- A sector-aware anchor (Damodaran industry margins as a blend, backlog) is the next candidate, validated the same way.
