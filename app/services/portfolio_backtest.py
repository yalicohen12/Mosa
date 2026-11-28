"""Portfolio value-vs-price backtest: the simulator (app.backtest.portfolio) over many tickers and four horizons.

Value histories (10 years, quarterly) are slow, so they are built in the background and kept on disk by
ValueHistoryService; a request only uses tickers that are ready and reports the rest as `pending`, so the page can
poll. "Market" is the reliable-ticker universe file (app/backtest/market_universe.csv).
"""
import csv
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from app.backtest.portfolio import Market, Policy, Result, Stock, equal_weight_hold, simulate
from app.repositories.market_data import MarketData
from app.services.value_history import ValueHistoryService

HORIZONS = (1, 3, 5, 10)
LEVELS = (0.0, 0.1, 0.2, 0.3)
YEARS = max(HORIZONS)
TRAIN_SHARE = 0.6
UNIVERSE_FILE = Path(__file__).resolve().parents[1] / "backtest" / "market_universe.csv"


def load_universe(path: Path = UNIVERSE_FILE) -> dict[str, str]:
    with open(path, newline="") as f:
        return {r["ticker"]: r["sector"] for r in csv.DictReader(f)}


@dataclass(frozen=True)
class HorizonResult:
    years: int
    start: date  # first day actually walked: later than asked when the data is shorter
    portfolio: Result
    benchmark: Result


@dataclass(frozen=True)
class PortfolioBacktest:
    used: list[str]
    skipped: dict[str, str]
    pending: list[str]
    horizons: list[HorizonResult] = field(default_factory=list)


@dataclass(frozen=True)
class Cell:
    buy_below: float
    sell_above: float
    result: Result


@dataclass(frozen=True)
class Optimised:
    years: int
    cells: list[Cell]  # whole window, in-sample
    benchmark: Result
    best: Cell
    split: date  # the first 60% of the window picks `train_best`, the rest is the held-out test
    train_best: Cell
    test: HorizonResult


class PortfolioBacktestService:
    def __init__(self, history: ValueHistoryService, market: MarketData, *, universe: dict[str, str] | None = None,
                 today=date.today, background: bool = True):
        self._history, self._market, self._today = history, market, today
        self._universe = load_universe() if universe is None else universe
        self._background = background
        self._stocks: dict[str, Stock] = {}
        self._skipped: dict[str, str] = {}
        self._queued: set[str] = set()
        self._day = today()
        self._pool: ThreadPoolExecutor | None = None

    # -- loading -------------------------------------------------------------------------------------------------
    def _build(self, t: str) -> None:
        try:
            h = self._history.get(t, YEARS)
            if not h.points:
                self._skipped[t] = h.reason or "no value history"
                return
            bars = self._market.prices(t).bars
            self._stocks[t] = Stock(t, self._universe.get(t, "Unknown"), [(b.date, b.close, b.adj_close) for b in bars],
                                    [(p.asof, p.bear, p.blended, p.bull) for p in h.points])
        except Exception as e:  # one broken ticker must not stop the rest (DataError, network)
            self._skipped[t] = f"{type(e).__name__}: {e}"[:200]
        finally:
            self._queued.discard(t)

    def _submit(self, t: str) -> None:
        if t in self._queued:
            return
        self._queued.add(t)
        if self._pool is None:
            self._pool = ThreadPoolExecutor(max_workers=2)  # ponytail: two workers keep us under the SEC and Yahoo rate limits
        self._pool.submit(self._build, t)

    def _stocks_for(self, tickers: list[str] | None) -> tuple[list[Stock], dict[str, str], list[str]]:
        if self._today() != self._day:  # a new day: histories and prices are stale
            self._stocks.clear(), self._skipped.clear()
            self._day = self._today()
        names = [t.upper() for t in tickers] if tickers else list(self._universe)
        for t in names:
            if t not in self._stocks and t not in self._skipped:
                if self._background:
                    self._submit(t)
                else:
                    self._build(t)
        used = [self._stocks[t] for t in names if t in self._stocks]
        skipped = {t: self._skipped[t] for t in names if t in self._skipped}
        pending = [t for t in names if t not in self._stocks and t not in self._skipped]
        return used, skipped, pending

    # -- runs ----------------------------------------------------------------------------------------------------
    def _start(self, years: int) -> date:
        return date.fromordinal(self._today().toordinal() - round(365.25 * years))

    def get(self, tickers: list[str] | None, policy: Policy) -> PortfolioBacktest:
        stocks, skipped, pending = self._stocks_for(tickers)
        if not stocks:
            return PortfolioBacktest([], skipped, pending)
        m = Market(stocks)
        out = []
        for y in HORIZONS:
            s = self._start(y)
            p, b = simulate(m, policy, start=s), equal_weight_hold(m, start=s)
            if p.equity:
                out.append(HorizonResult(y, p.equity[0][0], p, b))
        return PortfolioBacktest([s.ticker for s in stocks], skipped, pending, out)

    def optimise(self, tickers: list[str] | None, policy: Policy, years: int) -> Optimised | None:
        stocks, _, _ = self._stocks_for(tickers)
        if not stocks:
            return None
        m = Market(stocks)
        start = self._start(years)
        days = m.window(start, None)
        if len(days) < 10:
            return None
        split = days[int(len(days) * TRAIN_SHARE)]

        def grid(end: date | None) -> list[Cell]:
            return [Cell(b, s, simulate(m, replace(policy, buy_below=b, sell_above=s), start=start, end=end)) for b in LEVELS for s in LEVELS]

        cells, train = grid(None), grid(split)
        train_best = max(train, key=lambda c: c.result.total_return)
        test_policy = replace(policy, buy_below=train_best.buy_below, sell_above=train_best.sell_above)
        test_days = [d for d in days if d > split]
        ts = test_days[0] if test_days else split
        test = HorizonResult(years, ts, simulate(m, test_policy, start=ts), equal_weight_hold(m, start=ts))
        best = max(cells, key=lambda c: c.result.total_return)
        return Optimised(years, cells, equal_weight_hold(m, start=start), best, split, train_best, test)
