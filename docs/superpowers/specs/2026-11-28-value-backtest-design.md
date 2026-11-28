# Value-vs-price backtest: design

## Intent
Answer, per stock: "If I had bought when price was well below Mosa's value and sold when it was well above, what would that have returned versus just holding?" The user wants to see whether the distance between value and price has been a usable signal over the last 5 years.

## Goals
- One stock, daily price walk against Mosa's blended value, held constant between quarter-ends (a new filing is when value can change).
- Rule: buy when price <= value * (1 - B), sell when price >= value * (1 + S). One position at a time, long only, all-in/all-out, no costs by default.
- Result per (B, S): total return, annualised return, number of trades, % of time invested, max drawdown, plus the trades list.
- Always shown beside buy-and-hold over the same window (the benchmark to beat).
- Grid over B and S (e.g. 0/10/20/30%) shown as a heatmap of return vs buy-and-hold, so one lucky setting cannot mislead.
- A single selected (B, S) shows the price line, value line, and buy/sell markers.

## Non-goals
- Multi-stock or universe aggregation (later; one stock gives only a few trades, so say so in the UI).
- Shorting, position sizing, leverage, taxes, slippage models, dividends reinvestment beyond what the price series already adjusts for.
- Optimising thresholds automatically or recommending a pair.

## Anti-goals
- Look-ahead bias: value at any date must come only from `ValueHistoryService` points (already point-in-time). Never use a later quarter's value for an earlier date.
- Presenting a best-cell result as expected performance. The page states it is historical, in-sample, and few trades.

## Constraints
- Reuse `app/services/value_history.py` (quarterly points: price, bear/base/bull/blended) and `app/data/prices.py`. No new data sources, no new dependencies.
- Window: 5 years (existing `YEARS = 5`). Extending to 7 is a separate switch (my call; older filings/prices may fail on some tickers).
- Stocks with no value points (e.g. financials model) return a reason, as value-history does.
- Value is "blended" (25/50/25) by default, the same as the headline value (my call).

## Approaches considered
1. Quarterly signal on existing points: smallest, but ~20 checks and up to 3-month-late entries/exits. Rejected.
2. Daily price walk against a stepped value line: fair "what would I have done" test; picked.
3. Threshold grid on top of 2: shows sensitivity; picked as the second layer.

## Design
- `app/backtest/` (or `app/services/`): a pure function `simulate(prices, value_points, buy, sell) -> Result` (trades, equity curve, stats) and `grid(...)` calling it over B x S. No I/O.
- A service wires `ValueHistoryService` + `get_prices` into it, cached like value history (1 h).
- Endpoint `GET /api/companies/{ticker}/value-backtest` returns the grid, the buy-and-hold benchmark, and trades for a requested (B, S) (query params, defaults 20%/20%).
- Frontend: a section on the company page: grid heatmap + the price/value/markers chart + stats row. Uses existing ECharts kit and theme.
- Value is applied from a point's date onward until the next point; days before the first point are skipped.

## Left to the builder
- Exact file placement, response schema names, and the heatmap/marker styling.
- Treatment of the final open position (mark to the last price, shown as open).
- Test data: one hand-made price/value series with known trades as the core test.
