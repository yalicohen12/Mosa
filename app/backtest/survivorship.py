"""Survivorship-bias SENSITIVITY BOUND. Pure (no I/O), stdlib only. This does not remove the bias: names that failed or were
delisted have no prices or ticker map here, so they are absent. It asks instead: if the missing fraction f of names had returned
R, how much would the headline results change? It is a bound, not a model.

Crude on purpose:
- Every missing name gets the same return R over the horizon (no dispersion, no timing). R = -100% is entered as -99% in the IC
  panel, which works in log returns (ln(0.01), not -inf).
- Portfolio level: the benchmark becomes (1-f)*B + f*R (a buy-and-hold blend; the real benchmark rebalances daily). The rule is assumed
  to have held the missing names at weight tilt*f (tilt 1: same proportion as the benchmark; 2: twice, as a value rule tends to
  buy what looks cheap and later fails), the rest earning its own return P. Cash drag, costs and drawdowns are not adjusted.
- IC level: per date, k = n*f/(1-f) hypothetical names are added to the cross-section, all with the return R. Where they rank by gap
  is unknown, so three placements: 'uniform' (spread evenly across the date's gap distribution), 'pessimistic' (all in the cheapest
  gap quintile: looked cheap, failed: value traps), 'optimistic' (all in the dearest quintile: looked expensive and failed).
  With identical return R for every missing name and a -99% floor, Q5-Q1 on log returns is very sensitive to bucket sizes (+-1 name),
  so read the IC more than the spread at R = -100%.
- f is missing / pool (names with no current ticker over the pool they were counted in), the same at every horizon: failures that
  happened inside a short window are fewer, so f is an upper bound for 1y and 3y.
"""
import math
from dataclasses import dataclass

from app.backtest import ic

LOG_FLOOR = math.log(0.01)  # a -100% loss enters the log-return panel as -99%
SCENARIOS = (("-100%", -1.0), ("-50%", -0.5), ("universe average", None), ("0%", 0.0))  # None: the priced names' own average
QUINTILE = 0.2
PLACEMENTS = ("uniform", "pessimistic", "optimistic")


def missing_fraction(missing: int, priced: float) -> float:
    return missing / (missing + priced) if missing + priced > 0 else 0.0


def log_ret(r: float) -> float:
    return max(math.log1p(r), LOG_FLOOR) if r > -1 else LOG_FLOOR


# -- portfolio ----------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class PortfolioScenario:
    scenario: str
    ret: float  # the missing names' return over the horizon
    bench: float  # adjusted total returns
    rule: float
    excess: float
    rule_tilt: float  # the rule holding missing names at twice the benchmark's weight
    excess_tilt: float


def annualise(total: float, years: float) -> float:
    return (1 + total) ** (1 / years) - 1 if total > -1 and years > 0 else -1.0


def adjust_portfolio(rule_total: float, bench_total: float, f: float, tilt: float = 2.0) -> list[PortfolioScenario]:
    out = []
    for name, r in SCENARIOS:
        r = bench_total if r is None else r
        w = min(1.0, tilt * f)
        bench = (1 - f) * bench_total + f * r
        rule, rule_t = (1 - f) * rule_total + f * r, (1 - w) * rule_total + w * r
        out.append(PortfolioScenario(name, r, bench, rule, rule - bench, rule_t, rule_t - bench))
    return out


# -- IC / quantile spread -----------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class IcCell:
    mean_ic: float | None
    t_nw: float | None
    spread: float | None  # top minus bottom bucket, mean log return
    spread_t: float | None
    holds: bool  # mean IC keeps its original sign and |t_nw| >= 2


@dataclass(frozen=True)
class IcScenario:
    months: int
    scenario: str
    ret: float | None  # the missing names' simple return; None: per-date average of the priced names
    f: float
    cells: dict[str, IcCell]


def add_missing(panel: list[ic.Obs], months: int, f: float, r: float | None, placement: str) -> list[ic.Obs]:
    """The panel plus, per date, round(n*f/(1-f)) hypothetical names with forward return r and a gap placed per `placement`."""
    if f <= 0:
        return list(panel)
    out = list(panel)
    for d, rows in ic.by_date(panel).items():
        rs = [o for o in rows if months in o.fwd]
        k = round(len(rs) * f / (1 - f))
        if not rs or k == 0:
            continue
        gaps = sorted(o.gap for o in rs)
        fwd = sum(o.fwd[months] for o in rs) / len(rs) if r is None else log_ret(r)
        n = len(gaps)
        q = max(1, math.ceil(n * QUINTILE))
        lo, hi = {"pessimistic": (n - q, n), "optimistic": (0, q)}.get(placement, (0, n))  # the slice of the gap distribution they fall in
        sl = gaps[lo:hi]
        gs = [sl[min(len(sl) - 1, int((j + 0.5) * len(sl) / k))] for j in range(k)]
        out += [ic.Obs(f"~missing{j}", d, "~", g, {months: fwd}) for j, g in enumerate(gs)]
    return out


def _cell(panel: list[ic.Obs], months: int, base_mean: float | None) -> IcCell:
    x = [c for _, c, _ in ic.ic_series(panel, months)]
    s = ic.summarize(x, months)
    q = ic.quantile_spread(panel, months)
    holds = s.mean is not None and s.t_nw is not None and abs(s.t_nw) >= 2 and (base_mean is None or s.mean * base_mean > 0)
    return IcCell(s.mean, s.t_nw, q.spread.mean if q else None, q.spread.t_nw if q else None, holds)


def adjust_ic(panel: list[ic.Obs], months: int, f: float) -> list[IcScenario]:
    base = ic.summarize([c for _, c, _ in ic.ic_series(panel, months)], months).mean
    return [IcScenario(months, name, r, f, {p: _cell(add_missing(panel, months, f, r, p), months, base) for p in PLACEMENTS})
            for name, r in SCENARIOS]
