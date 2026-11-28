"""Value history (ADR 029): what Mosa's default assumptions would have said at each past quarter-end.

Runs the point-in-time backtest evaluator (app/backtest/runner.py) over a grid of dates, so each point uses only
facts filed, prices, beta and rates available on that date. No FastAPI, no I/O of its own (HistoryData supplies the inputs).
"""
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from app.backtest.runner import Skip, evaluate
from app.repositories.history import HistoryData

YEARS = 5
TTL_SECONDS = 3600


@dataclass(frozen=True)
class ValuePoint:
    asof: date
    price: float
    bear: float
    base: float
    bull: float
    blended: float  # 25/50/25 bear/base/bull, the same weights as the headline value


@dataclass(frozen=True)
class ValueHistory:
    ticker: str
    points: list[ValuePoint] = field(default_factory=list)
    reason: str | None = None  # why there are no points (e.g. financials use a different model), else None


def quarter_ends(today: date, years: int = YEARS) -> list[date]:
    """Calendar quarter-ends from `years` back up to the last one on or before `today`, oldest first."""
    out = []
    for y in range(today.year - years, today.year + 1):
        for m, d in ((3, 31), (6, 30), (9, 30), (12, 31)):
            q = date(y, m, d)
            if today.replace(year=today.year - years) <= q <= today:
                out.append(q)
    return out


class ValueHistoryService:
    def __init__(self, data: HistoryData, *, evaluate_fn: Callable = evaluate, today: Callable[[], date] = date.today):
        self._data, self._evaluate, self._today = data, evaluate_fn, today
        self._cache: dict[tuple[str, int], tuple[float, ValueHistory]] = {}  # ponytail: in-process (ADR 021: one worker); 1 h

    def get(self, ticker: str, years: int = YEARS) -> ValueHistory:
        ticker = ticker.upper()
        key = (ticker, years)
        hit = self._cache.get(key)
        if hit and time.time() - hit[0] < TTL_SECONDS:
            return hit[1]
        company, market = self._data.load(ticker)
        points, reasons = [], []
        for d in quarter_ends(self._today(), years):
            try:
                r = self._evaluate(company, market, d, horizons=(), mc_n=0)
            except Skip as e:
                reasons.append(str(e))
                continue
            if r["blended"] <= 0:  # a negative or zero value is not a chartable point (loss-making periods, model misfit)
                reasons.append("value not positive")
                continue
            points.append(ValuePoint(asof=d, price=r["price"], bear=r["bear"], base=r["base"], bull=r["bull"], blended=r["blended"]))
        result = ValueHistory(ticker, points, None if points else (reasons[-1] if reasons else "no dates to evaluate"))
        self._cache[key] = (time.time(), result)
        return result
