# Value-vs-price Backtest Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** For one stock, show what buying below and selling above Mosa's blended value would have returned over the last 5 years, next to buy-and-hold, across a grid of thresholds.

**Architecture:** A pure daily-walk simulator over daily bars and the quarterly `ValueHistory` points (value stepped between quarter-ends); a service that wires `ValueHistoryService` + `MarketData.prices`; one GET endpoint; one company-page section (grid heatmap, price/value/markers chart, stats).

**Tech Stack:** Python/FastAPI/pytest; React/ECharts/vitest (existing).

**Spec:** `docs/superpowers/specs/2026-11-28-value-backtest-design.md`

## Global Constraints

- Window is the existing 5 years (`YEARS = 5` in `app/services/value_history.py`); do not change it.
- Value is `ValuePoint.blended`; a point's value applies from its `asof` until the next point; days before the first point are not walked.
- One position, long only, all-in/all-out, no costs, no new dependencies, no new data sources.
- Buy when `close <= value * (1 - B)`; sell when `close >= value * (1 + S)`; the sell check only runs on days after the buy day. Signals use `close`; returns use `adj_close`.
- Always report buy-and-hold over the same walked days. An open position at the end is marked to the last `adj_close` and flagged `open`.
- Stocks with no value points return `reason` and empty results (as value-history does).
- UI states it is historical, in-sample, and few trades.

## Review Focus

- No value points (financials model, young company): empty result with `reason`, not an error.
- Price already below the buy line on the first walked day: buys that day.
- Never triggers: 0 trades, 0% strategy return, 0% invested, benchmark still shown.
- Position still open at the end: counted in return and flagged, not silently dropped.
- Thresholds B=S=0: no same-day buy-then-sell flapping.

## File Structure

- Create `app/backtest/valuewalk.py`: pure `simulate` and `grid`. No I/O.
- Create `app/services/value_backtest.py`: `ValueBacktestService`.
- Create `app/api/value_backtest.py`: router; register in `app/main.py` and `app/container.py`.
- Create `tests/test_valuewalk.py`, `tests/test_value_backtest.py`.
- Web: add API types/client/hook next to the value-history ones (`web/src/api/types.ts`, `client.ts`, `gen/schemas.ts`, `hooks.ts`), `web/src/charts/backtestOptions.ts` (+ test), `web/src/components/ValueBacktest.tsx`, mounted in `CompanyPage.tsx` beside `PriceValueChart`.

---

### Task 1: Pure simulator

**Files:**
- Create: `app/backtest/valuewalk.py`
- Test: `tests/test_valuewalk.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) Trade(buy_date: date, buy_price: float, sell_date: date | None, sell_price: float | None, open: bool)`
  - `@dataclass(frozen=True) Result(buy_below: float, sell_above: float, total_return: float, annualised: float, trades: list[Trade], pct_invested: float, max_drawdown: float)`
  - `simulate(days: list[Day], values: list[tuple[date, float]], buy_below: float, sell_above: float) -> Result`
  - `buy_and_hold(days: list[Day], values: list[tuple[date, float]]) -> Result` (same walked days, B/S fields 0)
  - `grid(days, values, buys: list[float], sells: list[float]) -> list[Result]`
  - `Day = tuple[date, float, float]` meaning `(date, close, adj_close)`; `values` is `(asof, blended)` sorted ascending.

- [ ] **Step 1: Write failing tests** in `tests/test_valuewalk.py`, hand-made series (value 100 from day 1):
  - `test_buys_below_and_sells_above`: closes 100, 75, 70, 90, 125, 130 with B=0.2, S=0.2 → one closed trade, buy at 75, sell at 125, `total_return == pytest.approx(125/75 - 1)` (adj_close = close).
  - `test_buys_on_first_day_when_already_cheap`: first close 70 → `trades[0].buy_date` is the first walked day.
  - `test_never_triggers`: closes stay 90..110 → `trades == []`, `total_return == 0`, `pct_invested == 0`.
  - `test_open_position_marked_to_last_price`: buys at 75, never sells, last close 100 → `trades[0].open` and `total_return == pytest.approx(100/75 - 1)`.
  - `test_zero_thresholds_do_not_flap_same_day`: B=S=0, close 100 then 100 → buy day 1, sell day 2, not both on day 1.
  - `test_value_steps_between_points`: values `[(d1, 100), (d3, 50)]`; a close of 60 on day 4 buys only because the value stepped to 50 doesn't make 60 cheap (assert no trade) while on day 2 it would (assert trade with value 100).
  - `test_days_before_first_value_are_skipped`: benchmark return uses only walked days.
  - `test_returns_use_adj_close_signals_use_close`: close and adj_close differ; assert the buy trigger follows close and the return follows adj_close.
  - `test_grid_returns_one_result_per_pair`: 2 buys × 3 sells → 6 results.
- [ ] **Step 2:** Run `.venv/bin/python -m pytest tests/test_valuewalk.py -q`. Expected: FAIL (module missing).
- [ ] **Step 3:** Implement the signatures above in `app/backtest/valuewalk.py`. Equity starts at 1.0 and compounds `adj_close` ratios on invested days; `annualised = (1 + total_return) ** (365.25 / span_days) - 1` over walked days; `max_drawdown` from the equity curve (negative or 0); `pct_invested` = invested days / walked days.
- [ ] **Step 4:** Re-run the tests. Expected: all PASS.
- [ ] **Step 5:** Commit `feat: add value-vs-price walk simulator` (with the attribution lines the project uses).

### Task 2: Service and endpoint

**Files:**
- Create: `app/services/value_backtest.py`, `app/api/value_backtest.py`
- Modify: `app/container.py` (add `backtest: ValueBacktestService` to `Container`, built from `history` and `m`), `app/main.py` (include router)
- Test: `tests/test_value_backtest.py` (pattern: `tests/test_value_history.py`, fake history/market via `build_container`, `app.dependency_overrides[get_container]`)

**Interfaces:**
- Consumes: Task 1; `ValueHistoryService.get(ticker) -> ValueHistory`; `MarketData.prices(ticker) -> PriceHistory` (`bars` with `close`, `adj_close`).
- Produces: `ValueBacktestService.get(ticker: str) -> BacktestResult` with `ticker`, `reason: str | None`, `grid: list[Result]` over `BUYS = SELLS = (0.0, 0.1, 0.2, 0.3)`, `benchmark: Result`, `walk: list[WalkPoint(date, close, value)]`. Endpoint `GET /api/companies/{ticker}/value-backtest?buy_below=0.2&sell_above=0.2` → `ValueBacktestOut` with the grid, the benchmark, `selected` (the Result for the query pair, which may be off-grid), its trades, `walk`, `reason`, and a `method` string stating historical/in-sample/few trades. Query params validated to `0 <= x <= 1`.

- [ ] **Step 1: Write failing tests:** (a) with fake history points and bars, response has 16 grid cells, benchmark, selected matching the query pair; (b) `reason` set and grid empty when history has no points; (c) out-of-range `buy_below=2` returns 422; (d) unknown ticker returns 404 (same global handler as value-history).
- [ ] **Step 2:** Run `.venv/bin/python -m pytest tests/test_value_backtest.py -q`. Expected: FAIL.
- [ ] **Step 3:** Implement service (reuse `ValueHistoryService` caching; `Day` rows from `bars` filtered to the first point's date onward) and router (copy the `value_history.py` controller shape: `Ticker` param, `ContainerDep`, global error handler).
- [ ] **Step 4:** Run the new tests plus `tests/test_value_history.py`. Expected: PASS.
- [ ] **Step 5:** Commit `feat: add value-backtest endpoint`.

### Task 3: Company-page section

**Files:**
- Create: `web/src/charts/backtestOptions.ts`, `web/src/charts/backtestOptions.test.ts`, `web/src/components/ValueBacktest.tsx`
- Modify: `web/src/api/types.ts`, `client.ts`, `gen/schemas.ts` (mirror how `ValueHistory` is declared and validated), `hooks.ts` (`useValueBacktest(ticker, buy, sell)` modelled on `useValueHistory`, queryKey includes both thresholds), `web/src/pages/CompanyPage.tsx` (mount next to `PriceValueChart` on the same tabs)
- Fixture: `web/src/fixtures/value-backtest.json`, wired in `client.ts` under the same `FIX` branch as value-history.

**Interfaces:**
- Consumes: Task 2 response shape.
- Produces: `backtestHeatmapOption({ t, grid, benchmark, compact }): EChartsOption` (cell = strategy return minus buy-and-hold, labelled), `backtestWalkOption({ t, walk, trades, compact }): EChartsOption` (price line, stepped value line, buy/sell markers).

- [ ] **Step 1: Write failing tests** in `backtestOptions.test.ts` (pattern: `options.test.ts`): heatmap has one datum per grid cell with the difference-from-benchmark value; walk option has a markers series with one point per trade endpoint and omits the sell marker for an open trade.
- [ ] **Step 2:** `npx --prefix web vitest run web/src/charts/backtestOptions.test.ts`. Expected: FAIL.
- [ ] **Step 3:** Implement the two option builders using `charts/kit.ts` helpers and the theme object `t`; implement `ValueBacktest.tsx` (heatmap, click a cell to set the selected B/S, walk chart, stats row: return, annualised, trades, % invested, max drawdown, each beside buy-and-hold; the `method` caveat text; `reason` empty-state). Follow `PriceValueChart.tsx` for `useChartTheme`/`useEChart`/`ChartFrame`.
- [ ] **Step 4:** Run `npm --prefix web run build && npx --prefix web vitest run`. Expected: PASS.
- [ ] **Step 5:** Commit `feat: add value backtest section to the company page`.

---

## Self-review

- Spec coverage: daily walk and stepped value (Task 1), rule and stats and benchmark (Task 1), grid (Tasks 1–2, heatmap in 3), selected markers chart (3), reuse of value-history and prices (2), reason on no points (2), caveat text (2, 3). Multi-stock and 7-year window are non-goals and have no task.
- Types: `Day`, `Trade`, `Result`, `BacktestResult` are named once and reused.
