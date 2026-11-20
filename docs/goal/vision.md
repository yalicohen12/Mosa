# Vision

A self-hosted web tool that, for a US large/mid-cap ticker, shows:

1. **Intrinsic value** from a DCF (scenario-based), a relative valuation, and a blended view, visualised like Alpha Spread (price vs value, operating model, football field, multiples vs history).
2. **Interactivity:** the user changes key assumptions (growth, margins, WACC, terminal growth/exit multiple) and sees the valuation update live.
3. **Monte Carlo:** distributions on the assumptions produce a distribution of intrinsic value, percentiles, probability value > price, and "how wrong can I be and still not lose money" (reverse view + tornado of drivers).

Inspiration: [Alpha Spread](https://www.alphaspread.com). Monte Carlo is our differentiator; Alpha Spread has no documented equivalent.

## Principles
- Forecasts are opinions. Defaults are history-based; the user owns the assumptions.
- One calculation engine (Python). The UI never reimplements valuation math.
- Free data only (SEC EDGAR, Yahoo Finance, FRED, Damodaran). Cache locally.
- Personal use: no auth, no multi-user, no deployment concerns.

## Non-goals
See [scope.md](scope.md).
