"""Value history (ADR 029): what Mosa's default assumptions would have said at each past quarter-end.

Runs the point-in-time backtest evaluator (app/backtest/runner.py) over a grid of dates, so each point uses only
facts filed, prices, beta and rates available on that date. No FastAPI, no I/O of its own (HistoryData supplies the inputs).
"""
import json
import time
from pathlib import Path
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from app.backtest.pit import PriceSeries
from app.backtest.runner import Skip, evaluate, sector
from app.engine.defaults import DEFAULTS_VERSION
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
    sector: str | None = None  # coarse sector from SIC (runner.sector), for names not in a sector-labelled list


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
    def __init__(self, data: HistoryData, *, evaluate_fn: Callable = evaluate, today: Callable[[], date] = date.today,
                 store_dir: Path | None = None):
        self._data, self._evaluate, self._today, self._dir = data, evaluate_fn, today, store_dir
        self._cache: dict[tuple[str, int], tuple[float, ValueHistory]] = {}  # ponytail: in-process (ADR 021: one worker); 1 h

    def _file(self, ticker: str, years: int) -> Path | None:
        return self._dir / f"{ticker}_{years}.json" if self._dir else None

    def _load(self, ticker: str, years: int) -> ValueHistory | None:
        """A history saved today (a new filing or price only moves values slowly); None when absent or from another day."""
        f = self._file(ticker, years)
        try:
            d = json.loads(f.read_text()) if f and f.exists() else None
            if not d or d["computed"] != self._today().isoformat() or d.get("model") != DEFAULTS_VERSION:  # a rule change invalidates saved histories
                return None
            return ValueHistory(ticker, [ValuePoint(date.fromisoformat(p[0]), *p[1:]) for p in d["points"]], d["reason"], d.get("sector"))
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def peek(self, ticker: str, years: int = YEARS) -> ValueHistory | None:
        """The history if already computed (memory or disk), without computing it."""
        ticker = ticker.upper()
        hit = self._cache.get((ticker, years))
        if hit and time.time() - hit[0] < TTL_SECONDS:
            return hit[1]
        h = self._load(ticker, years)
        if h:
            self._cache[(ticker, years)] = (time.time(), h)
        return h

    def prices(self, ticker: str) -> PriceSeries:
        """The long price series the values are computed from."""
        return self._data.prices(ticker.upper())

    def get(self, ticker: str, years: int = YEARS) -> ValueHistory:
        ticker = ticker.upper()
        key = (ticker, years)
        if (h := self.peek(ticker, years)) is not None:
            return h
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
        result = ValueHistory(ticker, points, None if points else (reasons[-1] if reasons else "no dates to evaluate"), sector(getattr(company, "sic", None)))
        self._cache[key] = (time.time(), result)
        if f := self._file(ticker, years):
            try:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps({"computed": self._today().isoformat(), "model": DEFAULTS_VERSION, "reason": result.reason, "sector": result.sector,
                                         "points": [[p.asof.isoformat(), p.price, p.bear, p.base, p.bull, p.blended] for p in points]}))
            except OSError:
                pass  # the store is a speed-up, never a requirement
        return result
