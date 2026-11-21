"""Quality scores across the universe (#105): Piotroski F and Altman Z'' for every US filer's latest fiscal year, so a
company's own score can be placed among its industry peers. Pure: universe facts in, one observation per company out.

The formulas mirror app/engine/quality.py on the tags SEC frames carry:
- Altman Z'' = 6.56 WC/TA + 3.26 RE/TA + 6.72 EBIT/TA + 1.05 equity/TL (book values only, so it needs no price; the
  market-value Z cannot be computed across the universe).
- Piotroski F: the nine signals, scored only when all nine can be computed, so every peer is on the same 0-9 scale.
  Leverage uses LongTermDebt (a filer with no such tag is treated as debt-free, as in the engine); gross margin uses
  GrossProfit / revenue.
Financials (SIC 60-67) are excluded: both scores are built for operating companies.
"""
from collections.abc import Iterable
from dataclasses import dataclass

from app.universe.baserates import REVENUE_TAGS, year_of

NI, CFO, GP, EBIT = "NetIncomeLoss", "NetCashProvidedByUsedInOperatingActivities", "GrossProfit", "OperatingIncomeLoss"
TA, TL, CA, CL, EQ, LTD, RE = ("Assets", "Liabilities", "AssetsCurrent", "LiabilitiesCurrent", "StockholdersEquity",
                               "LongTermDebt", "RetainedEarningsAccumulatedDeficit")
SHARES = "WeightedAverageNumberOfDilutedSharesOutstanding"
QUALITY_TAGS = [*REVENUE_TAGS, NI, CFO, GP, EBIT, TA, TL, CA, CL, EQ, LTD, RE, SHARES]
RECENT_YEARS = 2  # a company's latest year must be within this many years of the newest year in the universe


@dataclass(frozen=True)
class Observation:
    entity_id: str
    year: int
    revenue: float
    piotroski: float | None  # 0-9, only when all nine signals are computable
    altman_z2: float | None


Row = dict[str, float]


def quality_panel(rows: Iterable[tuple[str, str, str, float]]) -> dict[str, dict[int, Row]]:
    """entity -> year -> {tag: value}; revenue is the first of REVENUE_TAGS present, under the key 'revenue'."""
    out: dict[str, dict[int, Row]] = {}
    for eid, tag, period, value in rows:
        out.setdefault(eid, {}).setdefault(year_of(period), {})[tag] = value
    for years in out.values():
        for row in years.values():
            rev = next((row[t] for t in REVENUE_TAGS if t in row), None)
            if rev is not None:
                row["revenue"] = rev
    return out


def _div(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None or b == 0 else a / b


def altman_z2(r: Row) -> float | None:
    ta, tl = r.get(TA), r.get(TL)
    if ta is None or tl is None or ta <= 0 or tl <= 0:
        return None
    need = [r.get(CA), r.get(CL), r.get(RE), r.get(EBIT), r.get(EQ)]
    if any(v is None for v in need):
        return None
    ca, cl, re, ebit, eq = (float(v) for v in need if v is not None)
    return 6.56 * (ca - cl) / ta + 3.26 * re / ta + 6.72 * ebit / ta + 1.05 * eq / tl


def piotroski(c: Row, p: Row, p2: Row | None) -> float | None:
    ta_b, ta_b0 = p.get(TA), (p2 or {}).get(TA) or p.get(TA)
    roa, roa0 = _div(c.get(NI), ta_b), _div(p.get(NI), ta_b0)
    cfo = c.get(CFO)
    cfo_ta = _div(cfo, ta_b)
    lev, lev0 = _div(c.get(LTD, 0.0), ta_b), _div(p.get(LTD, 0.0), ta_b0)
    cr, cr0 = _div(c.get(CA), c.get(CL)), _div(p.get(CA), p.get(CL))
    gm, gm0 = _div(c.get(GP), c.get("revenue")), _div(p.get(GP), p.get("revenue"))
    tu, tu0 = _div(c.get("revenue"), ta_b), _div(p.get("revenue"), ta_b0)
    sh, sh0 = c.get(SHARES), p.get(SHARES)
    if (roa is None or cfo is None or roa0 is None or cfo_ta is None or lev is None or lev0 is None or cr is None
            or cr0 is None or gm is None or gm0 is None or tu is None or tu0 is None or sh is None or sh0 is None):
        return None
    signals = [roa > 0, cfo > 0, roa > roa0, cfo_ta > roa, lev < lev0, cr > cr0, sh <= sh0 * 1.001, gm > gm0, tu > tu0]
    return float(sum(signals))


def cross_section(data: dict[str, dict[int, Row]], sic: dict[str, int]) -> list[Observation]:
    """One observation per operating company: its latest year with both a current and a prior year."""
    newest = max((y for years in data.values() for y in years), default=0)
    out: list[Observation] = []
    for eid, years in data.items():
        s = sic.get(eid)
        if s is not None and 6000 <= s <= 6799:
            continue
        ys = sorted(y for y, r in years.items() if r.get("revenue", 0) > 0 and r.get(TA))
        if len(ys) < 2 or ys[-1] < newest - RECENT_YEARS or ys[-2] != ys[-1] - 1:
            continue
        cur, prev = years[ys[-1]], years[ys[-2]]
        prev2 = years.get(ys[-1] - 2)
        out.append(Observation(eid, ys[-1], cur["revenue"], piotroski(cur, prev, prev2), altman_z2(cur)))
    return out


def rank(values: list[float], x: float) -> float:
    """Percentile rank in [0, 1]: share below plus half the ties (a common integer score sits mid-group, not on top)."""
    if not values:
        return float("nan")
    below = sum(1 for v in values if v < x)
    ties = sum(1 for v in values if v == x)
    return (below + 0.5 * ties) / len(values)
