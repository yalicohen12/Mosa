"""Portfolio value-vs-price walk: many stocks, a few slots, and a policy for which cheap stock gets the slot.

Pure (no I/O). Same rule as valuewalk (buy when close <= value*(1-B), sell when close >= value*(1+S), signals on `close`,
returns on `adj_close`, a sell is only checked after the buy day) but a limited number of equal-weight slots; money not in
a slot sits in cash at 0%. Candidates are ranked by a weighted score of discount, conviction and quality, with an optional
cap on positions per sector.
"""
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date

Day = tuple[date, float, float]  # (date, close, adj_close)
ValueRow = tuple[date, float, float, float]  # (asof, bear, blended, bull), ascending


@dataclass(frozen=True)
class Stock:
    ticker: str
    sector: str
    days: list[Day]
    values: list[ValueRow]
    quality: float = 0.0  # 0..1, must be point-in-time when used (the live quality scores are latest-year only)


@dataclass(frozen=True)
class Policy:
    slots: int = 10
    buy_below: float = 0.2
    sell_above: float = 0.2
    w_discount: float = 1.0  # 1 - close/value
    w_conviction: float = 0.0  # bear/close - 1: above 0 means even the bear case is over the price
    w_quality: float = 0.0
    sector_cap: int | None = None


@dataclass(frozen=True)
class Trade:
    ticker: str
    buy_date: date
    buy_price: float
    sell_date: date | None
    sell_price: float | None
    open: bool


@dataclass(frozen=True)
class Result:
    total_return: float
    annualised: float
    max_drawdown: float
    pct_invested: float  # share of days with at least one position
    avg_positions: float
    trades: list[Trade] = field(default_factory=list)
    equity: list[tuple[date, float]] = field(default_factory=list)


@dataclass
class _Pos:
    units: float
    last_adj: float
    buy_date: date
    buy_price: float


def _summary(equity: list[tuple[date, float]], invested: list[int], trades: list[Trade]) -> Result:
    peak, dd = 1.0, 0.0
    for _, e in equity:
        peak = max(peak, e)
        dd = min(dd, e / peak - 1)
    total = equity[-1][1] - 1 if equity else 0.0
    span = (equity[-1][0] - equity[0][0]).days if equity else 0
    ann = (1 + total) ** (365.25 / span) - 1 if span > 0 else 0.0
    n = max(len(invested), 1)
    return Result(total, ann, dd, sum(1 for k in invested if k) / n, sum(invested) / n, trades, equity)


class _Feed:
    """One stock's bars by date plus the value row in force on any date."""

    def __init__(self, s: Stock):
        self.s = s
        self.bars = {d: (c, a) for d, c, a in s.days}
        self._asofs = [v[0] for v in s.values]

    def value(self, d: date) -> ValueRow | None:
        i = bisect_right(self._asofs, d) - 1
        return self.s.values[i] if i >= 0 else None


def _dates(feeds: list[_Feed]) -> list[date]:
    starts = [f.s.values[0][0] for f in feeds if f.s.values]
    if not starts:
        return []
    start = min(starts)
    return sorted({d for f in feeds for d in f.bars if d >= start})


def simulate(stocks: list[Stock], p: Policy) -> Result:
    feeds = [_Feed(s) for s in stocks]
    cash, held, trades, open_t = 1.0, {}, [], {}
    equity, invested = [], []
    for d in _dates(feeds):
        # mark to market on adj_close (carry the last price on days a stock has no bar)
        for f in feeds:
            if f.s.ticker in held and d in f.bars:
                held[f.s.ticker].last_adj = f.bars[d][1]
        # sells: only positions bought before today
        for f in feeds:
            pos, v = held.get(f.s.ticker), f.value(d)
            if pos and pos.buy_date < d and d in f.bars and v and f.bars[d][0] >= v[2] * (1 + p.sell_above):
                cash += pos.units * pos.last_adj
                trades.append(Trade(f.s.ticker, pos.buy_date, pos.buy_price, d, f.bars[d][0], False))
                del held[f.s.ticker]
        # buys: rank the cheap, fill free slots
        total = cash + sum(x.units * x.last_adj for x in held.values())
        sector_n: dict[str, int] = {}
        for f in feeds:
            if f.s.ticker in held:
                sector_n[f.s.sector] = sector_n.get(f.s.sector, 0) + 1
        cands = []
        for f in feeds:
            v = f.value(d)
            if f.s.ticker in held or d not in f.bars or not v or v[2] <= 0:
                continue
            close = f.bars[d][0]
            if close <= v[2] * (1 - p.buy_below):
                score = p.w_discount * (1 - close / v[2]) + p.w_conviction * (v[1] / close - 1) + p.w_quality * f.s.quality
                cands.append((score, f))
        for _, f in sorted(cands, key=lambda x: -x[0]):
            if len(held) >= p.slots:
                break
            if p.sector_cap is not None and sector_n.get(f.s.sector, 0) >= p.sector_cap:
                continue
            amount = min(cash, total / p.slots)
            if amount <= 0:
                break
            close, adj = f.bars[d]
            held[f.s.ticker] = _Pos(amount / adj, adj, d, close)
            cash -= amount
            sector_n[f.s.sector] = sector_n.get(f.s.sector, 0) + 1
        equity.append((d, cash + sum(x.units * x.last_adj for x in held.values())))
        invested.append(len(held))
    for t, pos in held.items():
        trades.append(Trade(t, pos.buy_date, pos.buy_price, None, None, True))
    return _summary(equity, invested, trades)


def equal_weight_hold(stocks: list[Stock]) -> Result:
    """Benchmark: each day, the average adj_close return of every stock that has a value and a bar on both days."""
    feeds = [_Feed(s) for s in stocks]
    e, prev, equity = 1.0, {}, []
    for d in _dates(feeds):
        rets = []
        for f in feeds:
            if d in f.bars and f.value(d):
                a = f.bars[d][1]
                if f.s.ticker in prev:
                    rets.append(a / prev[f.s.ticker] - 1)
                prev[f.s.ticker] = a
        if rets:
            e *= 1 + sum(rets) / len(rets)
        equity.append((d, e))
    return _summary(equity, [1] * len(equity), [])
