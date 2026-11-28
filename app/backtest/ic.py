"""Signal quality: does Mosa's value gap predict the price move that follows? Pure (no I/O), stdlib only.

The signal at a quarter-end t is gap = ln(blended value / close). The outcome is the forward log return of the adjusted
close over h months. Everything is measured per date first (a cross-section of stocks) and only then tested across
dates, never pooled. Overlapping horizons make the dates' ICs autocorrelated, so t-stats use Newey-West and a
non-overlapping subsample is shown beside them.
"""
import calendar
import math
import statistics as st
from bisect import bisect_left
from dataclasses import dataclass
from datetime import date

HORIZONS = (3, 6, 12, 24, 36, 60)  # months
MIN_NAMES = 8  # cross-section needed for a date's IC
MIN_SECTOR_NAMES = 5
MIN_SECTOR_DATES = 12
MIN_EC_POINTS = 20
PRICE_TOL_DAYS = 5


@dataclass(frozen=True)
class Obs:
    ticker: str
    asof: date
    sector: str
    gap: float
    fwd: dict[int, float]  # months -> forward log return, only the horizons that are fully in the data


def add_months(d: date, m: int) -> date:
    y, mo = divmod(d.month - 1 + m, 12)
    y += d.year
    return date(y, mo + 1, min(d.day, calendar.monthrange(y, mo + 1)[1]))


def price_on_or_after(dates: list[date], prices: list[float], d: date) -> float | None:
    """The price on `d` or the next trading day, if that is within a few days (else the data has a hole: skip, never guess)."""
    i = bisect_left(dates, d)
    return prices[i] if i < len(dates) and (dates[i] - d).days <= PRICE_TOL_DAYS else None


def forward_returns(dates: list[date], adj: list[float], asof: date, horizons=HORIZONS) -> dict[int, float]:
    p0 = price_on_or_after(dates, adj, asof)
    if not p0 or p0 <= 0:
        return {}
    out = {}
    for m in horizons:
        p1 = price_on_or_after(dates, adj, add_months(asof, m))
        if p1 and p1 > 0:
            out[m] = math.log(p1 / p0)
    return out


def build_panel(stocks) -> list[Obs]:
    """One Obs per (stock, value point). `stocks`: objects with ticker, sector, days [(date, close, adj_close)] and
    values [(asof, bear, blended, bull)] (app.backtest.portfolio.Stock)."""
    panel = []
    for s in stocks:
        if not s.days:
            continue
        ds, close, adj = [d[0] for d in s.days], [d[1] for d in s.days], [d[2] for d in s.days]
        for asof, _, blended, _ in s.values:
            c = price_on_or_after(ds, close, asof)
            if not c or c <= 0 or blended <= 0:
                continue
            f = forward_returns(ds, adj, asof)
            if f:
                panel.append(Obs(s.ticker, asof, s.sector, math.log(blended / c), f))
    return panel


def rank(x: list[float]) -> list[float]:
    """Average ranks (ties share the mean rank)."""
    o = sorted(range(len(x)), key=x.__getitem__)
    r = [0.0] * len(x)
    i = 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and x[o[j + 1]] == x[o[i]]:
            j += 1
        for k in range(i, j + 1):
            r[o[k]] = (i + j) / 2
        i = j + 1
    return r


def pearson(a: list[float], b: list[float]) -> float | None:
    if len(a) < 3:
        return None
    ma, mb = sum(a) / len(a), sum(b) / len(b)
    sa, sb = sum((x - ma) ** 2 for x in a), sum((y - mb) ** 2 for y in b)
    if sa <= 0 or sb <= 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(sa * sb)


def spearman(a: list[float], b: list[float]) -> float | None:
    return pearson(rank(a), rank(b))


def _demean_by_sector(g: list[float], f: list[float], sectors: list[str]) -> tuple[list[float], list[float]]:
    by: dict[str, list[int]] = {}
    for i, s in enumerate(sectors):
        by.setdefault(s, []).append(i)
    g, f = list(g), list(f)
    for idx in by.values():
        mg, mf = sum(g[i] for i in idx) / len(idx), sum(f[i] for i in idx) / len(idx)
        for i in idx:
            g[i] -= mg
            f[i] -= mf
    return g, f


def by_date(panel: list[Obs]) -> dict[date, list[Obs]]:
    out: dict[date, list[Obs]] = {}
    for o in panel:
        out.setdefault(o.asof, []).append(o)
    return dict(sorted(out.items()))


def rank_ic(rows: list[Obs], months: int, sector_neutral: bool = False, min_names: int = MIN_NAMES) -> float | None:
    """Spearman correlation of gap and forward return across the stocks of one date. Sector-neutral: both are demeaned
    within sector first, so the IC says nothing about which sector is cheap."""
    rs = [o for o in rows if months in o.fwd]
    if len(rs) < min_names:
        return None
    g, f = [o.gap for o in rs], [o.fwd[months] for o in rs]
    if sector_neutral:
        g, f = _demean_by_sector(g, f, [o.sector for o in rs])
    return spearman(g, f)


def ic_series(panel: list[Obs], months: int, sector_neutral: bool = False, sector: str | None = None) -> list[tuple[date, float, int]]:
    """(date, IC, names) per date. With `sector`, only that sector's names (needs MIN_SECTOR_NAMES per date)."""
    out = []
    for d, rows in by_date(panel).items():
        if sector is not None:
            rows = [o for o in rows if o.sector == sector]
        ic = rank_ic(rows, months, sector_neutral, MIN_SECTOR_NAMES if sector is not None else MIN_NAMES)
        if ic is not None:
            out.append((d, ic, sum(months in o.fwd for o in rows)))
    return out


def newey_west_t(x: list[float], lag: int) -> float | None:
    """t-stat of the mean with a Bartlett-kernel long-run variance, so overlapping (autocorrelated) observations do not overstate it."""
    n = len(x)
    if n < 3:
        return None
    m = sum(x) / n
    e = [v - m for v in x]
    var = sum(v * v for v in e) / n
    for l in range(1, min(lag, n - 1) + 1):
        var += 2 * (1 - l / (lag + 1)) * sum(e[i] * e[i - l] for i in range(l, n)) / n
    return m / math.sqrt(var / n) if var > 0 else None


def naive_t(x: list[float]) -> float | None:
    if len(x) < 3:
        return None
    sd = st.stdev(x)
    return (sum(x) / len(x)) / (sd / math.sqrt(len(x))) if sd > 0 else None


def nw_lag(months: int) -> int:
    return max(0, months // 3 - 1)  # quarterly dates: a h-month return overlaps the next h/3-1 dates


@dataclass(frozen=True)
class Summary:
    n: int
    mean: float | None
    t_nw: float | None
    t_naive: float | None
    hit: float | None
    ir: float | None  # mean / stdev across dates


def summarize(x: list[float], months: int) -> Summary:
    if not x:
        return Summary(0, None, None, None, None, None)
    sd = st.stdev(x) if len(x) > 1 else 0.0
    mean = sum(x) / len(x)
    return Summary(len(x), mean, newey_west_t(x, nw_lag(months)), naive_t(x), sum(v > 0 for v in x) / len(x), mean / sd if sd > 0 else None)


def non_overlapping(x: list[float], months: int) -> list[float]:
    """Every (h/3)-th quarterly date, so no two forward windows share days; plain t-stat applies."""
    return x[:: max(1, months // 3)]


@dataclass(frozen=True)
class Quantiles:
    buckets: int
    means: list[float]  # mean forward return per bucket (lowest gap first), averaged over dates
    spread: Summary  # top minus bottom bucket per date, tested across dates
    monotonicity: float | None  # Spearman of bucket number vs mean return


def quantile_spread(panel: list[Obs], months: int) -> Quantiles | None:
    """Per date, sort by gap into 5 buckets (3 when under 30 names), take each bucket's mean return, then average over dates."""
    per, spreads, k = [], [], 5
    for rows in by_date(panel).values():
        rs = sorted((o for o in rows if months in o.fwd), key=lambda o: o.gap)
        n = len(rs)
        if n < MIN_NAMES:
            continue
        k = 5 if n >= 30 else 3
        b: list[list[float]] = [[] for _ in range(k)]
        for i, o in enumerate(rs):
            b[i * k // n].append(o.fwd[months])
        m = [sum(v) / len(v) for v in b]
        per.append((k, m))
    if not per:
        return None
    k = max(set(p[0] for p in per), key=[p[0] for p in per].count)  # a date with a different bucket count is left out of the average
    per = [m for kk, m in per if kk == k]
    means = [sum(m[i] for m in per) / len(per) for i in range(k)]
    return Quantiles(k, means, summarize([m[-1] - m[0] for m in per], months), spearman(list(range(k)), means))


@dataclass(frozen=True)
class EcSlope:
    n: int
    beta: float | None  # r_h = a + beta * gap; positive means price moved toward value
    half_life_months: float | None  # only when 0 < beta < 1: months for half the gap to close


def ec_slope(gaps: list[float], rets: list[float], months: int) -> EcSlope:
    n = len(gaps)
    if n < MIN_EC_POINTS:
        return EcSlope(n, None, None)
    mg, mr = sum(gaps) / n, sum(rets) / n
    sg = sum((g - mg) ** 2 for g in gaps)
    if sg <= 0:
        return EcSlope(n, None, None)
    beta = sum((g - mg) * (r - mr) for g, r in zip(gaps, rets)) / sg
    # beta is the share of the gap closed in `months`; half the gap is gone after months * ln(.5) / ln(1 - beta)
    hl = months * math.log(0.5) / math.log(1 - beta) if 0 < beta < 1 else None
    return EcSlope(n, beta, hl)


def stock_slopes(panel: list[Obs]) -> dict[str, dict[int, EcSlope]]:
    by: dict[str, list[Obs]] = {}
    for o in panel:
        by.setdefault(o.ticker, []).append(o)
    return {t: {m: ec_slope([o.gap for o in rs if m in o.fwd], [o.fwd[m] for o in rs if m in o.fwd], m) for m in HORIZONS} for t, rs in by.items()}
