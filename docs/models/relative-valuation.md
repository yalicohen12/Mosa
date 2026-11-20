# Relative Valuation

## Multiples
P/E, P/B, P/S, EV/Sales, EV/EBITDA, EV/EBIT, EV/FCFF (TTM and forward where the user supplies forecasts).

## Comparisons
1. **Own history:** multiple at each filing date, point-in-time (price on date ÷ fundamentals known at that date). Show median/percentile bands.
2. **Peers:** curated peer list per ticker (default from sector/industry, user-editable). Show median and range.
3. **Industry (Damodaran):** reference only.

## Implied value
Implied price = peer/historical median multiple × company metric (adjusted to equity for EV multiples). Each yields a bar in the football field.

## Caveats surfaced in UI
Negative earnings -> multiple not meaningful (shown as n/m). Cyclical companies: use normalised/mid-cycle earnings option.

## Blend
Intrinsic value shown = weighted DCF and relative (default 50/50, user adjustable), with each component always visible.
