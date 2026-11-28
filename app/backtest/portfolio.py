"""Portfolio value-vs-price walk: many stocks, a few slots, and a policy for which cheap stock gets the slot.

Pure (no I/O). Same rule as valuewalk (buy when close <= value*(1-B), sell when close >= value*(1+S), signals on `close`,
returns on `adj_close`, a sell is only checked after the buy day) but a limited number of equal-weight slots; money not in
a slot sits in cash at 0%. Candidates are ranked by a weighted score of discount, conviction and quality, with an optional
cap on positions per sector.
"""
from bisect import bisect_right
from dataclasses import dataclass, field
from functools import cached_property
from datetime import date

from app.backtest.pit import DELIST_GAP_DAYS, DELIST_RETURN

Day = tuple[date, float, float]  # (date, close, adj_close)
ValueRow = tuple[date, float, float, float]  # (asof, bear, blended, bull), ascending


@dataclass(frozen=True)
class Stock:
    ticker: str
    sector: str
    days: list[Day]
    values: list[ValueRow]
    quality: float = 0.0  # 0..1, must be point-in-time when used (the live quality scores are latest-year only)

    @cached_property
    def rows(self) -> dict[date, tuple[float, float, float, float, float]]:
        """date -> (close, adj_close, bear, blended, bull) for each bar on or after the first value, value stepped between points."""
        asofs = [v[0] for v in self.values]
        out = {}
        for d, c, a in self.days:
            i = bisect_right(asofs, d) - 1
            if i >= 0:
                out[d] = (c, a, self.values[i][1], self.values[i][2], self.values[i][3])
        return out


    @cached_property
    def drift(self) -> dict[date, float | None]:
        """date -> how much the blended value changed over the last four quarterly points (about a year); None before there are five.
        A value that swings by half in a year is not an anchor to buy against."""
        asofs = [v[0] for v in self.values]
        out = {}
        for d in self.rows:
            i = bisect_right(asofs, d) - 1
            out[d] = self.values[i][2] / self.values[i - 4][2] - 1 if i >= 4 and self.values[i - 4][2] > 0 else None
        return out


@dataclass(frozen=True)
class Policy:
    slots: int = 10
    buy_below: float = 0.2
    sell_above: float = 0.2
    w_discount: float = 1.0  # 1 - close/value
    w_conviction: float = 0.0  # bear/close - 1: above 0 means even the bear case is over the price
    w_quality: float = 0.0
    sector_cap: int | None = None
    max_drift: float | None = None  # buy only stocks whose value moved by no more than this over the last year (either way); None = no filter
    cost: float = 0.0  # fraction of the traded amount lost on each buy and each sell (spread, fees)
    invert: bool = False  # the mirror rule, as a control: buy B above value, sell S below it; if value means anything this should do worse


@dataclass(frozen=True)
class Trade:
    ticker: str
    buy_date: date
    buy_price: float
    sell_date: date | None
    sell_price: float | None
    open: bool
    mark: float | None = None  # an open trade's latest close
    delisted: bool = False  # closed because the stock stopped trading: sell_price is the last close times (1 + DELIST_RETURN), an assumed terminal loss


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
    last_close: float = 0.0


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


class Market:
    """Stocks indexed by date once, so a grid of runs over the same stocks does not rebuild it."""

    def __init__(self, stocks: list[Stock]):
        self.by_date: dict[date, list[tuple[Stock, tuple]]] = {}
        for s in stocks:
            for d, row in s.rows.items():
                self.by_date.setdefault(d, []).append((s, row))
        self.dates = sorted(self.by_date)
        # a stock whose last bar is > DELIST_GAP_DAYS before the newest bar in the data has stopped trading: ticker -> its last bar date
        self.delisted: dict[str, date] = {}
        for s in stocks:
            if s.rows and self.dates and (self.dates[-1] - (last := max(s.rows))).days > DELIST_GAP_DAYS:
                self.delisted[s.ticker] = last

    def window(self, start: date | None, end: date | None) -> list[date]:
        return [d for d in self.dates if (start is None or d >= start) and (end is None or d <= end)]


def _market(x: "list[Stock] | Market") -> Market:
    return x if isinstance(x, Market) else Market(x)


def simulate(stocks: "list[Stock] | Market", p: Policy, start: date | None = None, end: date | None = None) -> Result:
    m = _market(stocks)
    cash, held, trades = 1.0, {}, []
    equity, invested = [], []
    for d in m.window(start, end):
        today = m.by_date[d]
        by_t = {s.ticker: row for s, row in today}
        for t, pos in held.items():  # mark to market on adj_close (carry the last price on days a stock has no bar)
            if t in by_t:
                pos.last_adj, pos.last_close = by_t[t][1], by_t[t][0]
        for t in [t for t in held if t not in by_t and t in m.delisted and d > m.delisted[t]]:
            pos = held.pop(t)  # stopped trading: realise the assumed terminal loss instead of carrying the last mark forever
            cash += pos.units * pos.last_adj * (1 + DELIST_RETURN)
            trades.append(Trade(t, pos.buy_date, pos.buy_price, d, pos.last_close * (1 + DELIST_RETURN), False, delisted=True))
        def sell_now(row: tuple) -> bool:
            return row[0] <= row[3] * (1 - p.sell_above) if p.invert else row[0] >= row[3] * (1 + p.sell_above)

        for t in [t for t, pos in held.items() if pos.buy_date < d and t in by_t and sell_now(by_t[t])]:
            pos = held.pop(t)  # sells: only positions bought before today
            cash += pos.units * pos.last_adj * (1 - p.cost)
            trades.append(Trade(t, pos.buy_date, pos.buy_price, d, by_t[t][0], False))
        if len(held) < p.slots:
            cands = []
            for s, (close, adj, bear, value, _) in today:
                if s.ticker in held or value <= 0:
                    continue
                if p.max_drift is not None and ((dr := s.drift[d]) is None or abs(dr) > p.max_drift):
                    continue
                if p.invert:
                    if close >= value * (1 + p.buy_below):
                        cands.append((p.w_discount * (close / value - 1) + p.w_quality * s.quality, s))
                elif close <= value * (1 - p.buy_below):
                    cands.append((p.w_discount * (1 - close / value) + p.w_conviction * (bear / close - 1) + p.w_quality * s.quality, s))
            if cands:
                total = cash + sum(x.units * x.last_adj for x in held.values())
                sector_n: dict[str, int] = {}
                sectors = {s.ticker: s.sector for s, _ in today}
                for t in held:
                    sector_n[sectors.get(t, "")] = sector_n.get(sectors.get(t, ""), 0) + 1
                for _, s in sorted(cands, key=lambda x: -x[0]):
                    if len(held) >= p.slots:
                        break
                    if p.sector_cap is not None and sector_n.get(s.sector, 0) >= p.sector_cap:
                        continue
                    amount = min(cash, total / p.slots)
                    if amount <= 0:
                        break
                    close, adj = by_t[s.ticker][0], by_t[s.ticker][1]
                    held[s.ticker] = _Pos(amount * (1 - p.cost) / adj, adj, d, close, close)
                    cash -= amount
                    sector_n[s.sector] = sector_n.get(s.sector, 0) + 1
        equity.append((d, cash + sum(x.units * x.last_adj for x in held.values())))
        invested.append(len(held))
    for t, pos in held.items():
        trades.append(Trade(t, pos.buy_date, pos.buy_price, None, None, True, pos.last_close))
    return _summary(equity, invested, trades)


def equal_weight_hold(stocks: "list[Stock] | Market", start: date | None = None, end: date | None = None) -> Result:
    """Benchmark: each day, the average adj_close return of every stock that has a value and a bar on both days."""
    m = _market(stocks)
    e, prev, equity = 1.0, {}, []
    for d in m.window(start, end):
        rets = [DELIST_RETURN for t in [t for t in prev if t in m.delisted and d > m.delisted[t]] if prev.pop(t)]  # terminal loss, once
        for s, row in m.by_date[d]:
            if s.ticker in prev:
                rets.append(row[1] / prev[s.ticker] - 1)
            prev[s.ticker] = row[1]
        if rets:
            e *= 1 + sum(rets) / len(rets)
        equity.append((d, e))
    return _summary(equity, [1] * len(equity), [])


def hold_one(days: list[Day], start: date | None = None, end: date | None = None) -> Result:
    """One instrument bought on the first day of the window and held (an index fund as a yardstick)."""
    w = [d for d in days if (start is None or d[0] >= start) and (end is None or d[0] <= end)]
    equity = [(d[0], d[2] / w[0][2]) for d in w]
    return _summary(equity, [1] * len(equity), [])


def shuffled(stocks: list[Stock], seed: int) -> list[Stock]:
    """Placebo: each stock keeps its own prices but gets another stock's value/price ratio path, so the value signal carries
    no information about it. The bear and bull cases are kept at the same proportion to the blended value."""
    import random
    others = stocks[:]
    random.Random(seed).shuffle(others)
    out = []
    for s, o in zip(stocks, others):
        ratio = {d: (r[2] / r[0], r[3] / r[0], r[4] / r[0]) for d, r in o.rows.items()}
        vals = [(d, c * q[0], c * q[1], c * q[2]) for d, c, _ in s.days if (q := ratio.get(d))]
        out.append(Stock(s.ticker, s.sector, s.days, vals, s.quality))
    return out
