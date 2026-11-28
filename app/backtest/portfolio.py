"""Portfolio value-vs-price walk: many stocks, a few slots, and a policy for which cheap stock gets the slot.

Pure (no I/O). Same rule as valuewalk (buy when close <= value*(1-B), sell when close >= value*(1+S), signals on `close`,
returns on `adj_close`, a sell is only checked after the buy day) but a limited number of equal-weight slots; money not in
a slot sits in cash at 0%. Candidates are ranked by a weighted score of discount, conviction and quality, with an optional
cap on positions per sector.
"""
import random
from bisect import bisect_right
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import cached_property
from datetime import date, timedelta

from app.backtest.valuewalk import MAX_VALUE_AGE_DAYS

from app.backtest.pit import DELIST_GAP_DAYS, DELIST_RETURN

Day = tuple[date, float, float]  # (date, close, adj_close)
ValueRow = tuple[date, float, float, float]  # (asof, bear, blended, bull), ascending
DRIFT_TOLERANCE_DAYS = 30


@dataclass(frozen=True)
class Stock:
    ticker: str
    sector: str
    days: list[Day]
    values: list[ValueRow]
    quality: float = 0.0  # 0..1, must be point-in-time when used (the live quality scores are latest-year only)

    @cached_property
    def rows(self) -> dict[date, tuple[float, float, float, float, float, bool]]:
        """date -> (close, adj_close, bear, blended, bull, fresh) for each bar on or after the first value, value stepped between points.
        `fresh` is False once the value in force is older than MAX_VALUE_AGE_DAYS (later quarters were skipped or non-positive):
        a stale value is not tradeable, so a held position is exited and nothing new is bought."""
        asofs = [v[0] for v in self.values]
        out = {}
        for d, c, a in self.days:
            i = bisect_right(asofs, d) - 1
            if i >= 0:
                out[d] = (c, a, self.values[i][1], self.values[i][2], self.values[i][3], (d - asofs[i]).days <= MAX_VALUE_AGE_DAYS)
        return out

    @cached_property
    def drift(self) -> dict[date, float | None]:
        """date -> how much the blended value changed over about the last year (the point nearest 365 days before the one in force,
        within DRIFT_TOLERANCE_DAYS); None when there is no such point. A value that swings by half in a year is not an anchor to buy against."""
        asofs = [v[0] for v in self.values]
        out = {}
        for d in self.rows:
            i = bisect_right(asofs, d) - 1
            out[d] = None
            target = asofs[i] - timedelta(days=365)
            j = bisect_right(asofs, target)
            near = [k for k in (j - 1, j) if 0 <= k < i]
            if near:
                k = min(near, key=lambda k: abs((asofs[k] - target).days))
                if abs((asofs[k] - target).days) <= DRIFT_TOLERANCE_DAYS and self.values[k][2] > 0:
                    out[d] = self.values[i][2] / self.values[k][2] - 1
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


Member = Callable[[str, date], bool]  # was this ticker in the index on this date (app.backtest.membership)


def simulate(stocks: "list[Stock] | Market", p: Policy, start: date | None = None, end: date | None = None, member: Member | None = None) -> Result:
    """`member`: a stock can only be BOUGHT on days it is a member; a held stock that leaves the index stays held (sold by the usual rules)."""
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

        for t in [t for t, pos in held.items() if pos.buy_date < d and t in by_t and (sell_now(by_t[t]) or not by_t[t][5])]:
            pos = held.pop(t)  # sells (or a forced exit on a stale value): only positions bought before today
            cash += pos.units * pos.last_adj * (1 - p.cost)
            trades.append(Trade(t, pos.buy_date, pos.buy_price, d, by_t[t][0], False))
        if len(held) < p.slots:
            cands = []
            for s, (close, adj, bear, value, _, fresh) in today:
                if s.ticker in held or value <= 0 or not fresh or (member and not member(s.ticker, d)):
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


def equal_weight_hold(stocks: "list[Stock] | Market", start: date | None = None, end: date | None = None, member: Member | None = None) -> Result:
    """Benchmark: each day, the average adj_close return of every stock that has a value and a bar on both days.
    With `member`, only stocks that were members on the PREVIOUS day (the day the position is held from) count: the benchmark is
    rebalanced daily to equal weight over the current members, so joiners enter and leavers drop out without being sold at a loss."""
    m = _market(stocks)
    e, prev, equity, pd = 1.0, {}, [], None
    for d in m.window(start, end):
        rets = [DELIST_RETURN for t in [t for t in prev if t in m.delisted and d > m.delisted[t]] if prev.pop(t) and (not member or member(t, pd))]  # terminal loss, once (only if it was still a member)
        for s, row in m.by_date[d]:
            if s.ticker in prev and (not member or member(s.ticker, pd)):
                rets.append(row[1] / prev[s.ticker] - 1)
            prev[s.ticker] = row[1]
        pd = d
        if rets:
            e *= 1 + sum(rets) / len(rets)
        equity.append((d, e))
    return _summary(equity, [1] * len(equity), [])


def hold_one(days: list[Day], start: date | None = None, end: date | None = None) -> Result:
    """One instrument bought on the first day of the window and held (an index fund as a yardstick)."""
    w = [d for d in days if (start is None or d[0] >= start) and (end is None or d[0] <= end)]
    equity = [(d[0], d[2] / w[0][2]) for d in w]
    return _summary(equity, [1] * len(equity), [])


def _px(s: Stock) -> tuple[list[date], list[float]]:
    return [d[0] for d in s.days], [d[1] for d in s.days]


def _close_on(px: tuple[list[date], list[float]], d: date) -> float | None:
    """Last close on or before d."""
    i = bisect_right(px[0], d) - 1
    return px[1][i] if i >= 0 else None


def shuffled(stocks: list[Stock], seed: int) -> list[Stock]:
    """Placebo: stock A gets another stock B's value/price ratio, but the signal still moves with A's own price. At each of A's
    value dates, A's value is ratio_B(asof) * close_A(asof), held constant to the next quarter like the real step series, so
    A's own price drops still create "cheap" readings (the real signal's reversal bias) while the value carries no information about A.
    B is never A (a random single cycle). A date where B has no fresh value or price is dropped, as a skipped quarter would be."""
    if len(stocks) < 2:
        return list(stocks)
    order = stocks[:]
    random.Random(seed).shuffle(order)
    donor = {order[i].ticker: order[(i + 1) % len(order)] for i in range(len(order))}
    pxs = {s.ticker: _px(s) for s in stocks}
    out = []
    for s in stocks:
        b = donor[s.ticker]
        b_asofs = [v[0] for v in b.values]
        vals = []
        for asof, *_ in s.values:
            j = bisect_right(b_asofs, asof) - 1
            cb, ca = _close_on(pxs[b.ticker], asof), _close_on(pxs[s.ticker], asof)
            if j < 0 or cb is None or ca is None or (asof - b_asofs[j]).days > MAX_VALUE_AGE_DAYS:
                continue
            _, bear, mid, bull = b.values[j]
            k = ca / cb
            vals.append((asof, bear * k, mid * k, bull * k))
        out.append(Stock(s.ticker, s.sector, s.days, vals, s.quality))
    return out


def dip_control(stocks: list[Stock], lag_days: int = 91) -> list[Stock]:
    """Second control, no model information: each stock's "value" at each value date is its own close about three months earlier
    (bear and bull keep the real proportions to the blended value). Buying below it is plain dip-buying."""
    out = []
    for s in stocks:
        px = _px(s)
        vals = []
        for asof, bear, mid, bull in s.values:
            p = _close_on(px, asof - timedelta(days=lag_days))
            if p is not None and mid > 0:
                vals.append((asof, p * bear / mid, p, p * bull / mid))
        out.append(Stock(s.ticker, s.sector, s.days, vals, s.quality))
    return out
