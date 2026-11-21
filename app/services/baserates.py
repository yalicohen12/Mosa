"""Base-rate service (ADR 019): the outside view for assumption sliders. No FastAPI, no SQL.

Building the panel reads ~1.6M universe rows, so it is done once per universe version and kept in memory as per-metric
arrays (`baserates.MetricTable`); a request is then a few vector masks. The version (jobs, last fetch, SIC count) is
re-read on every call, so a refresh or SIC fill is picked up without a restart.
"""
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from app.universe import baserates

REBUILD_AFTER_S = 60.0  # while a SIC fill writes continuously, rebuild at most once a minute instead of on every request
MIN_N = 30  # below this a percentile is noise: report "insufficient sample" (issue #104)

# Which universe metric is the outside view for which assumption. Growth y1 is a one-year growth rate, so it is compared
# with one-year growth; the horizon is compared via the implied 5-year CAGR; margin and capex targets are levels.
COMPANY_METRICS = ("rev_cagr_1y", "rev_cagr_5y", "ebit_margin", "capex_pct_rev")


class UniverseReader(Protocol):
    def facts(self, market: str, tags: list[str]) -> list[tuple[str, str, str, float]]: ...
    def sic_codes(self, market: str) -> dict[str, int]: ...
    def version(self, market: str) -> tuple[int, str | None, int]: ...


SIZE_LABEL = {"<1B": ("under $1B", 0), "1B-10B": ("$1B-$10B", 1), "10B-100B": ("$10B-$100B", 2), "100B+": ("over $100B", 3)}


@dataclass(frozen=True)
class Group:
    bucket: str | None
    sic2: int | None
    widened: bool  # True when the narrower group had fewer than MIN_N observations
    buckets: tuple[str, ...] | None = None  # several adjacent size buckets (bucket is then None)
    division: tuple[str, int, int] | None = None  # an SIC division (name, first, last 2-digit group); sic2 is then None

    @property
    def label(self) -> str:
        parts = ["US filers"]
        if self.buckets:
            span = {("<1B", "1B-10B"): "under $10B", ("1B-10B", "10B-100B"): "$1B-$100B", ("10B-100B", "100B+"): "over $10B"}
            key = tuple(sorted(self.buckets, key=lambda b: SIZE_LABEL[b][1]))
            parts.append(f"with {span.get(key, ' or '.join(SIZE_LABEL[b][0] for b in key))} revenue")
        elif self.bucket:
            parts.append(f"with {SIZE_LABEL[self.bucket][0]} revenue")
        if self.division:
            parts.append(f"in {self.division[0]} (SIC {self.division[1]:02d}-{self.division[2]:02d})")
        elif self.sic2 is not None:
            parts.append(f"in SIC {self.sic2:02d}xx")
        return " ".join(parts)


def _neighbour(bucket: str) -> str:
    """The adjacent size bucket to merge with: the next smaller one for the largest bucket, else the next larger one."""
    order = sorted(SIZE_LABEL, key=lambda b: SIZE_LABEL[b][1])
    i = order.index(bucket)
    return order[i - 1] if i == len(order) - 1 else order[i + 1]


@dataclass(frozen=True)
class Rate:
    metric: str
    group: Group
    summary: baserates.Summary


@dataclass(frozen=True)
class CompanyRates:
    available: bool
    reason: str | None
    as_of: str | None
    bucket: str | None
    sic2: int | None
    rates: dict[str, Rate]


@dataclass(frozen=True)
class _Built:
    version: tuple[int, str | None, int]
    built_at: float
    tables: dict[str, baserates.MetricTable]
    sic2_of: np.ndarray


class BaseRateService:
    def __init__(self, reader: UniverseReader, market: str = "US", rebuild_after_s: float = REBUILD_AFTER_S,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self._reader, self._market = reader, market
        self._rebuild_after_s, self._clock = rebuild_after_s, clock
        self._built: _Built | None = None
        self._lock = threading.Lock()

    def _current(self) -> _Built | None:
        """None when no universe has been fetched yet."""
        version = self._reader.version(self._market)
        if version[0] == 0:
            return None
        with self._lock:  # one build at a time; concurrent requests wait for it instead of each reading 1.6M rows
            b = self._built
            stale = b is not None and b.version != version
            # a new fetch job always rebuilds at once; a changed SIC count alone waits for the throttle
            urgent = b is not None and b.version[:2] != version[:2]
            if b is None or stale and (urgent or self._clock() - b.built_at >= self._rebuild_after_s):
                data = baserates.panel(self._reader.facts(self._market, baserates.TAGS))
                index = {e: i for i, e in enumerate(data)}
                sic2_of = np.full(len(index), -1, dtype=np.int64)
                for e, sic in self._reader.sic_codes(self._market).items():
                    if e in index:
                        sic2_of[index[e]] = sic // 100
                self._built = _Built(version, self._clock(), {m: baserates.table(m, data, index) for m in baserates.METRICS}, sic2_of)
            return self._built

    def query(self, metric: str, bucket: str | None = None, sic2: int | None = None) -> tuple[Rate | None, str | None]:
        """(rate, as_of); rate is None when the universe has not been built."""
        if metric not in baserates.METRICS:
            raise ValueError(f"unknown metric {metric!r}; one of {sorted(baserates.METRICS)}")
        b = self._current()
        if b is None:
            return None, None
        s = baserates.summarize(b.tables[metric], b.sic2_of, bucket=bucket, sic2=sic2, min_n=MIN_N)
        return Rate(metric, Group(bucket, sic2, widened=False), s), b.version[1]

    def for_company(self, revenue_usd: float | None, sic: int | None) -> CompanyRates:
        """Each slider metric against the narrowest peer group with at least MIN_N observations:
        same size and industry, then same size, then all US filers."""
        b = self._current()
        if b is None:
            return CompanyRates(False, "universe_not_built", None, None, None, {})
        bucket = baserates.size_bucket(revenue_usd) if revenue_usd and revenue_usd > 0 else None
        sic2 = sic // 100 if sic and sic > 0 else None
        rates: dict[str, Rate] = {}
        for m in COMPANY_METRICS:
            tried = self._ladder(bucket, sic2)
            for i, g in enumerate(tried):
                s = baserates.summarize(b.tables[m], b.sic2_of, bucket=g.bucket, sic2=g.sic2, min_n=MIN_N, buckets=g.buckets,
                                        sic2_range=g.division[1:] if g.division else None)
                if s.n >= MIN_N or i == len(tried) - 1:
                    rates[m] = Rate(m, Group(g.bucket, g.sic2, i > 0, g.buckets, g.division), s)
                    break
        return CompanyRates(True, None, b.version[1], bucket, sic2, rates)

    @staticmethod
    def _ladder(bucket: str | None, sic2: int | None) -> list[Group]:
        """Narrowest first, keeping the industry as long as possible (#267): a mega-cap software company compared with all
        mega caps (mostly retailers, median margin ~5%) looks extreme for the wrong reason.
        same size + industry -> neighbouring size + industry -> same size + SIC division -> same size -> all US filers."""
        division = baserates.sic_division(sic2) if sic2 is not None else None
        steps: list[Group] = [Group(bucket, sic2, False)]
        if bucket is not None and sic2 is not None:
            steps.append(Group(None, sic2, True, buckets=(bucket, _neighbour(bucket))))
        if bucket is not None and division is not None:
            steps.append(Group(bucket, None, True, division=division))
        steps += [Group(bucket, None, True), Group(None, None, True)]
        out: list[Group] = []
        seen: set[tuple] = set()
        for g in steps:  # dedupe on the filter (not the widened flag), keep order
            key = (g.bucket, g.sic2, g.buckets, g.division)
            if key not in seen:
                seen.add(key)
                out.append(g)
        return out
