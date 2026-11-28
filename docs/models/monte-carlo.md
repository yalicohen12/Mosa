# Monte Carlo

Purpose: show how wrong the assumptions can be before the investment loses money.

## Inputs (distributions)
Per variable: distribution type (normal / triangular / lognormal), parameters, bounds. Defaults centred on the base scenario with width from history (e.g. historical growth volatility). Implemented for revenue growth and target margin: widths fitted to realised errors of the defaults, scaled by the company's own growth and margin volatility (ADR 023, [mc-calibration](../validation/mc-calibration.md)).
Variables: revenue growth (start and fade), terminal margin, WACC (or β/ERP), terminal growth (or exit multiple), capex intensity.

## Sampling
- N = 10,000 default, seeded for reproducibility.
- **Correlation:** Gaussian copula with a user-visible correlation matrix (growth↔margin positive, WACC↔terminal growth positive). Independent draws understate dispersion.
- **Constraints:** clamp/reject draws with WACC ≤ g + 1 pt or g ≥ risk-free rate. Report rejection rate.
- Growth is sampled as a path (autocorrelated), not independent per year.

## Outputs
- Histogram of per-share value with current price marked.
- Percentiles P5/P25/P50/P75/P95, mean.
- P(value > price), expected return, downside (P10 value vs price).
- **Tornado:** variance contribution (rank correlation or one-at-a-time ± shocks) per input.
- **"How wrong can I be":** price's percentile in the distribution + reverse-DCF breakeven values per assumption.

## Honest caveats shown in UI
- Terminal value is typically 60–80% of value, so results lean on terminal assumptions.
- The distribution reflects the user's chosen uncertainty, not the market's.

## Implementation
Vectorised numpy: the DCF is written to accept arrays so all draws run in a single pass.
