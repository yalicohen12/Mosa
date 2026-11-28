"""Value-vs-price backtest (design 2026-11-28): the daily walk over ValueHistory's quarterly points and daily bars.

Reuses ValueHistoryService (point-in-time values, cached) and MarketData.prices; the simulation itself is pure
(app.backtest.valuewalk) and cheap, so it is not cached.
"""
from dataclasses import dataclass, field

from app.backtest.valuewalk import Result, buy_and_hold, grid, simulate
from app.repositories.market_data import MarketData
from app.services.value_history import ValueHistoryService

LEVELS = (0.0, 0.1, 0.2, 0.3)


@dataclass(frozen=True)
class BacktestResult:
    ticker: str
    reason: str | None = None
    grid: list[Result] = field(default_factory=list)
    benchmark: Result | None = None
    selected: Result | None = None
    walk: list[tuple] = field(default_factory=list)  # (date, close, value in force)


class ValueBacktestService:
    def __init__(self, history: ValueHistoryService, market: MarketData):
        self._history, self._market = history, market

    def get(self, ticker: str, buy_below: float, sell_above: float) -> BacktestResult:
        h = self._history.get(ticker)
        if not h.points:
            return BacktestResult(h.ticker, reason=h.reason)
        values = [(p.asof, p.blended) for p in h.points]
        days = [(b.date, b.close, b.adj_close) for b in self._market.prices(h.ticker).bars if b.date >= values[0][0]]
        walk, i = [], 0
        for d, close, _ in days:
            while i + 1 < len(values) and values[i + 1][0] <= d:
                i += 1
            walk.append((d, close, values[i][1]))
        return BacktestResult(h.ticker, None, grid(days, values, LEVELS, LEVELS), buy_and_hold(days, values),
                              simulate(days, values, buy_below, sell_above), walk)
