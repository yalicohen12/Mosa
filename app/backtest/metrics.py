"""Backtest statistics. Pure functions over observation rows; no I/O.

An observation is one (ticker, as-of date): model value/price, P(value > price), and realised forward returns.
Cross-sectional statistics are computed per as-of date and then averaged, so one market regime cannot dominate
(the standard information-coefficient method), with a pooled number alongside.
"""
import math
from collections import defaultdict
from dataclasses import dataclass
from statistics import mean, median

from scipy import stats


@dataclass(frozen=True)
class Obs:
    ticker: str
    asof: str
    group: str  # sector or other bucket
    ratio: float  # model value / price (base scenario)
    prob: float | None  # Monte Carlo P(value > price)
    excess: dict[int, float | None]  # horizon years -> forward total return minus market total return


def _rank_ic(xs: list[float], ys: list[float]) -> float | None:
    if len(xs) < 5 or len(set(xs)) < 2 or len(set(ys)) < 2:
        return None
    return float(stats.spearmanr(xs, ys).statistic)


def rank_ic(obs: list[Obs], horizon: int) -> dict[str, float | int | None]:
    """Spearman correlation of log(value/price) with forward excess return: mean of per-date ICs, its t-stat, and pooled."""
    by_date: dict[str, list[Obs]] = defaultdict(list)
    for o in obs:
        if o.excess.get(horizon) is not None and o.ratio > 0:
            by_date[o.asof].append(o)
    ics = [ic for rows in by_date.values()
           if (ic := _rank_ic([math.log(o.ratio) for o in rows], [o.excess[horizon] for o in rows])) is not None]
    pooled_rows = [o for rows in by_date.values() for o in rows]
    pooled = _rank_ic([math.log(o.ratio) for o in pooled_rows], [o.excess[horizon] for o in pooled_rows])
    t = None
    if len(ics) >= 2:
        sd = stats.tstd(ics)
        t = mean(ics) / (sd / math.sqrt(len(ics))) if sd > 0 else None
    return {"mean_ic": mean(ics) if ics else None, "t_stat": t, "dates": len(ics), "pooled_ic": pooled, "n": len(pooled_rows)}


def quintiles(obs: list[Obs], horizon: int, k: int = 5) -> list[dict[str, float | int]]:
    """Rank each date's names by value/price into k buckets (1 = most expensive, k = cheapest); mean and median excess return per bucket."""
    buckets: dict[int, list[float]] = defaultdict(list)
    by_date: dict[str, list[Obs]] = defaultdict(list)
    for o in obs:
        if o.excess.get(horizon) is not None:
            by_date[o.asof].append(o)
    for rows in by_date.values():
        rows = sorted(rows, key=lambda o: o.ratio)
        for i, o in enumerate(rows):
            buckets[min(k, 1 + i * k // len(rows))].append(o.excess[horizon])
    return [{"bucket": b, "n": len(v), "mean_excess": mean(v), "median_excess": median(v)} for b, v in sorted(buckets.items()) if v]


def calibration(obs: list[Obs], horizon: int, edges: tuple[float, ...] = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)) -> dict:
    """Reliability table of P(value > price) against the outcome 'beat the market over the horizon', plus Brier scores.

    `brier_ref` is the score of always forecasting the sample base rate; skill = 1 - brier / brier_ref (> 0 means the probability adds information).
    """
    pairs = [(o.prob, 1.0 if o.excess[horizon] > 0 else 0.0) for o in obs if o.prob is not None and o.excess.get(horizon) is not None]
    if not pairs:
        return {"n": 0, "bins": [], "brier": None, "brier_ref": None, "skill": None, "base_rate": None}
    rows = []
    for lo, hi in zip(edges, edges[1:]):
        b = [(p, y) for p, y in pairs if lo <= p < hi or (hi == edges[-1] and p == hi)]
        if b:
            rows.append({"lo": lo, "hi": hi, "n": len(b), "mean_prob": mean(p for p, _ in b), "hit_rate": mean(y for _, y in b)})
    base = mean(y for _, y in pairs)
    brier = mean((p - y) ** 2 for p, y in pairs)
    ref = mean((base - y) ** 2 for _, y in pairs)
    return {"n": len(pairs), "bins": rows, "brier": brier, "brier_ref": ref, "skill": (1 - brier / ref) if ref > 0 else None, "base_rate": base}


def prob_deciles(obs: list[Obs], horizon: int, equal_count: bool = False) -> list[dict[str, float | int]]:
    """Ten buckets of P(value > price) against forward excess return vs the market.

    Fixed-width buckets (0.0-0.1 ... 0.9-1.0) by default; `equal_count` ranks the observations instead (ties keep their order),
    which is the useful view when the probabilities pile up near 0 and 1. `hit_rate` is the share that beat the market.
    """
    rows = sorted((o.prob, o.excess[horizon]) for o in obs if o.prob is not None and o.excess.get(horizon) is not None)
    buckets: dict[int, list[tuple[float, float]]] = defaultdict(list)
    for i, (p, x) in enumerate(rows):
        buckets[min(9, i * 10 // len(rows)) if equal_count else min(9, int(p * 10))].append((p, x))
    return [{"decile": d + 1, "lo": min(p for p, _ in v), "hi": max(p for p, _ in v), "n": len(v), "mean_prob": mean(p for p, _ in v),
             "mean_excess": mean(x for _, x in v), "median_excess": median(x for _, x in v), "hit_rate": mean(x > 0 for _, x in v)}
            for d, v in sorted(buckets.items())]


def ratio_summary(obs: list[Obs], key: str = "group") -> list[dict[str, float | int | str]]:
    """Median and quartiles of value/price per group (or per as-of date with key='asof'), sorted by median."""
    g: dict[str, list[float]] = defaultdict(list)
    for o in obs:
        g[getattr(o, key)].append(o.ratio)
    out = []
    for name, v in g.items():
        q = stats.mstats.mquantiles(v, [0.25, 0.5, 0.75]) if len(v) >= 2 else [v[0]] * 3
        out.append({key: name, "n": len(v), "p25": float(q[0]), "median": float(q[1]), "p75": float(q[2])})
    return sorted(out, key=lambda r: r["median"])


def return_status(rows: list[dict], horizons: tuple[int, ...]) -> dict[int, dict[str, int]]:
    """Per horizon: observations with a normal forward return (ok), a terminal delisting return (delisted, see pit.DELIST_RETURN),
    and no usable return (missing: horizon not reached or no bars), so silent drops are visible."""
    return {h: {k: sum(1 for r in rows if r.get(f"status_{h}y") == k) for k in ("ok", "delisted", "missing")} for h in horizons}
