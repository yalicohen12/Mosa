"""Value-vs-price walk: buy when price is B below Mosa's value, sell when S above, checked daily.

Pure (no I/O). `values` is the quarterly point-in-time blended value, held constant between points; days before the
first point are not walked. Signals use `close` (comparable to the value); returns use `adj_close` (dividends/splits).
"""
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date

Day = tuple[date, float, float]  # (date, close, adj_close)
MAX_VALUE_AGE_DAYS = 135  # a quarterly value older than this (the next quarters were skipped) is stale: untradeable, any position is exited


@dataclass(frozen=True)
class Trade:
    buy_date: date
    buy_price: float
    sell_date: date | None
    sell_price: float | None
    open: bool


@dataclass(frozen=True)
class Result:
    buy_below: float
    sell_above: float
    total_return: float
    annualised: float
    trades: list[Trade]
    pct_invested: float
    max_drawdown: float


def _walk(days: list[Day], values: list[tuple[date, float]]) -> list[tuple[Day, float]]:
    """Each day with the value in force that day (latest point on or before it); 0.0 when that value is older than
    MAX_VALUE_AGE_DAYS, which `simulate` reads as stale (exit, no buy)."""
    asofs = [a for a, _ in values]
    out = []
    for d in days:
        i = bisect_right(asofs, d[0]) - 1
        if i >= 0:
            out.append((d, values[i][1] if (d[0] - asofs[i]).days <= MAX_VALUE_AGE_DAYS else 0.0))
    return out


def _result(b: float, s: float, walked: list[tuple[Day, float]], held: list[bool], trades: list[Trade]) -> Result:
    """`held[i]`: the position is held across the move from day i-1 to day i."""
    equity, peak, dd = 1.0, 1.0, 0.0
    for i in range(1, len(walked)):
        if held[i]:
            equity *= walked[i][0][2] / walked[i - 1][0][2]
        peak = max(peak, equity)
        dd = min(dd, equity / peak - 1)
    span = (walked[-1][0][0] - walked[0][0][0]).days if walked else 0
    ann = equity ** (365.25 / span) - 1 if span > 0 else 0.0
    n = max(len(walked) - 1, 1)
    return Result(b, s, equity - 1, ann, trades, sum(held) / n, dd)


def simulate(days: list[Day], values: list[tuple[date, float]], buy_below: float, sell_above: float) -> Result:
    walked = _walk(days, values)
    held = [False] * len(walked)
    trades: list[Trade] = []
    buy: tuple[date, float] | None = None
    in_pos = False
    for i, ((dt, close, _), v) in enumerate(walked):
        if in_pos and (v <= 0 or close >= v * (1 + sell_above)):  # sell is only checked on days after the buy day; a stale value forces the exit
            trades.append(Trade(buy[0], buy[1], dt, close, False))
            in_pos = False
        elif not in_pos and v > 0 and close <= v * (1 - buy_below):
            buy, in_pos = (dt, close), True
        # position is held for the move into the next day when it is open after today's decision
        if i + 1 < len(walked):
            held[i + 1] = in_pos
    if in_pos:
        trades.append(Trade(buy[0], buy[1], None, None, True))
    return _result(buy_below, sell_above, walked, held, trades)


def buy_and_hold(days: list[Day], values: list[tuple[date, float]]) -> Result:
    walked = _walk(days, values)
    return _result(0.0, 0.0, walked, [False] + [True] * max(len(walked) - 1, 0), [])


def grid(days: list[Day], values: list[tuple[date, float]], buys: list[float], sells: list[float]) -> list[Result]:
    return [simulate(days, values, b, s) for b in buys for s in sells]
