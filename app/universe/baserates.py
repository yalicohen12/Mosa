"""Pure base-rate math over universe facts: per-company metrics by year, then a distribution for (metric, size bucket, SIC2).

Size buckets use revenue in the metric's start year (the outside view asks "companies that started where this one is").
Survivorship and acquisitions inflate growth rates; callers should show `n` and say so.
"""
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

REVENUE_TAGS = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"]  # first present wins
EBIT, CAPEX = "OperatingIncomeLoss", "PaymentsToAcquirePropertyPlantAndEquipment"
TAGS = [*REVENUE_TAGS, EBIT, CAPEX]

# (label, lower bound, upper bound) in USD of start-year revenue
SIZE_BUCKETS: list[tuple[str, float, float]] = [
    ("<1B", 0.0, 1e9), ("1B-10B", 1e9, 1e10), ("10B-100B", 1e10, 1e11), ("100B+", 1e11, float("inf")),
]
# metric -> years between start and end (0 = a level, measured in a single year)
METRICS: dict[str, int] = {
    "rev_cagr_1y": 1, "rev_cagr_3y": 3, "rev_cagr_5y": 5, "ebit_margin": 0, "ebit_margin_change_5y": 5, "capex_pct_rev": 0,
}
PCTS = (5, 10, 25, 50, 75, 90, 95)


@dataclass(frozen=True)
class Distribution:
    metric: str
    size_bucket: str | None
    sic2: int | None
    n: int
    percentiles: dict[str, float] | None  # None when n < min_n
    first_year: int | None  # start years covered
    last_year: int | None


def year_of(period: str) -> int:
    """CY2023 / CY2023Q4I -> 2023."""
    return int(period[2:6])


def size_bucket(revenue: float) -> str | None:
    for label, lo, hi in SIZE_BUCKETS:
        if lo <= revenue < hi:
            return label
    return None


def panel(rows: Iterable[tuple[str, str, str, float]]) -> dict[str, dict[int, dict[str, float]]]:
    """entity -> year -> {revenue, ebit, capex}; revenue takes the first tag present in REVENUE_TAGS order."""
    raw: dict[str, dict[int, dict[str, float]]] = {}
    for eid, tag, period, value in rows:
        raw.setdefault(eid, {}).setdefault(year_of(period), {})[tag] = value
    out: dict[str, dict[int, dict[str, float]]] = {}
    for eid, years in raw.items():
        for y, tags in years.items():
            rev = next((tags[t] for t in REVENUE_TAGS if t in tags), None)
            row: dict[str, float] = {}
            if rev is not None:
                row["revenue"] = rev
            if EBIT in tags:
                row["ebit"] = tags[EBIT]
            if CAPEX in tags:
                row["capex"] = tags[CAPEX]
            out.setdefault(eid, {})[y] = row
    return out


def _margin(r: dict[str, float]) -> float | None:
    rev, ebit = r.get("revenue"), r.get("ebit")
    return ebit / rev if rev and rev > 0 and ebit is not None else None


def observations(metric: str, data: dict[str, dict[int, dict[str, float]]]) -> list[tuple[str, int, float, float]]:
    """(entity_id, start_year, start_revenue, value) for every company-year where the metric is defined."""
    if metric not in METRICS:
        raise ValueError(f"unknown metric {metric!r}; one of {sorted(METRICS)}")
    span = METRICS[metric]
    out: list[tuple[str, int, float, float]] = []
    for eid, years in data.items():
        for y0, r0 in years.items():
            rev0 = r0.get("revenue")
            if rev0 is None or rev0 <= 0:
                continue
            r1 = years.get(y0 + span) if span else r0
            if r1 is None:
                continue
            v: float | None = None
            if metric.startswith("rev_cagr"):
                rev1 = r1.get("revenue")
                v = (rev1 / rev0) ** (1 / span) - 1 if rev1 is not None and rev1 > 0 else None
            elif metric == "ebit_margin":
                v = _margin(r0)
            elif metric == "ebit_margin_change_5y":
                m0, m1 = _margin(r0), _margin(r1)
                v = m1 - m0 if m0 is not None and m1 is not None else None
            elif metric == "capex_pct_rev":
                v = r0["capex"] / rev0 if "capex" in r0 else None
            if v is not None and np.isfinite(v):
                out.append((eid, y0, rev0, v))
    return out


def distribution(metric: str, data: dict[str, dict[int, dict[str, float]]], sic: dict[str, int], *,
                 bucket: str | None = None, sic2: int | None = None, min_n: int = 10) -> Distribution:
    """Empirical distribution of `metric` across company-years, filtered by start-year size bucket and 2-digit SIC."""
    if bucket is not None and bucket not in {b[0] for b in SIZE_BUCKETS}:
        raise ValueError(f"unknown size bucket {bucket!r}")
    obs = [(y, v) for eid, y, rev0, v in observations(metric, data)
           if (bucket is None or size_bucket(rev0) == bucket) and (sic2 is None or sic.get(eid, -1) // 100 == sic2)]
    n = len(obs)
    pct = None
    if n >= min_n:
        vals = np.array([v for _, v in obs])
        pct = {f"p{q}": float(np.percentile(vals, q)) for q in PCTS}
    years = [y for y, _ in obs]
    return Distribution(metric=metric, size_bucket=bucket, sic2=sic2, n=n, percentiles=pct,
                        first_year=min(years) if years else None, last_year=max(years) if years else None)


QUANTILES = tuple(range(1, 100))  # p1..p99: enough for a client to place any value without another request


@dataclass(frozen=True)
class MetricTable:
    """One metric's observations as arrays, so filtering by size bucket and industry is a vector mask, not a Python loop."""
    metric: str
    entity: np.ndarray  # int index into the panel's entity list
    year: np.ndarray
    start_revenue: np.ndarray
    value: np.ndarray


def table(metric: str, data: dict[str, dict[int, dict[str, float]]], index: dict[str, int]) -> MetricTable:
    obs = observations(metric, data)
    return MetricTable(metric=metric, entity=np.array([index[e] for e, _, _, _ in obs], dtype=np.int64),
                       year=np.array([y for _, y, _, _ in obs], dtype=np.int64),
                       start_revenue=np.array([r for _, _, r, _ in obs], dtype=float), value=np.array([v for _, _, _, v in obs], dtype=float))


@dataclass(frozen=True)
class Summary:
    n: int
    percentiles: dict[str, float] | None  # p5..p95; None when n < min_n
    quantiles: list[float] | None  # p1..p99; None when n < min_n
    first_year: int | None
    last_year: int | None


# SIC divisions as ranges of 2-digit major groups (OSHA/SEC SIC manual), used as the step between an industry and everyone
SIC_DIVISIONS: list[tuple[str, int, int]] = [
    ("agriculture", 1, 9), ("mining", 10, 14), ("construction", 15, 17), ("manufacturing", 20, 39),
    ("transportation, communications and utilities", 40, 49), ("wholesale trade", 50, 51), ("retail trade", 52, 59),
    ("finance, insurance and real estate", 60, 67), ("services", 70, 89), ("public administration", 91, 99),
]


def sic_division(sic2: int) -> tuple[str, int, int] | None:
    return next((d for d in SIC_DIVISIONS if d[1] <= sic2 <= d[2]), None)


def summarize(t: MetricTable, sic2_of: np.ndarray, *, bucket: str | None, sic2: int | None, min_n: int,
              buckets: tuple[str, ...] | None = None, sic2_range: tuple[int, int] | None = None) -> Summary:
    """`sic2_of[entity]` is the 2-digit SIC or -1 when unknown. `buckets` (several size buckets) and `sic2_range` (a span
    of 2-digit groups, e.g. one SIC division) widen `bucket` and `sic2`; pass one form or the other."""
    mask = np.ones(len(t.value), dtype=bool)
    sizes = buckets if buckets is not None else ((bucket,) if bucket is not None else ())
    if sizes:
        size_mask = np.zeros(len(t.value), dtype=bool)
        for b in sizes:
            bounds = next(((lo, hi) for label, lo, hi in SIZE_BUCKETS if label == b), None)
            if bounds is None:
                raise ValueError(f"unknown size bucket {b!r}")
            size_mask |= (t.start_revenue >= bounds[0]) & (t.start_revenue < bounds[1])
        mask &= size_mask
    if sic2_range is not None:
        codes = sic2_of[t.entity]
        mask &= (codes >= sic2_range[0]) & (codes <= sic2_range[1])
    elif sic2 is not None:
        mask &= sic2_of[t.entity] == sic2
    vals, years = t.value[mask], t.year[mask]
    n = int(vals.size)
    if n == 0:
        return Summary(0, None, None, None, None)
    ok = n >= min_n
    return Summary(n=n, percentiles={f"p{q}": float(v) for q, v in zip(PCTS, np.percentile(vals, PCTS))} if ok else None,
                   quantiles=[float(v) for v in np.percentile(vals, QUANTILES)] if ok else None,
                   first_year=int(years.min()), last_year=int(years.max()))

