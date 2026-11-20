"""Universe refresh: run a source's jobs, skip ones fetched recently, store each job atomically (ADR 016)."""
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from app.data.errors import DataError
from app.universe import baserates
from app.universe.repository import UniverseRepository
from app.universe.sources.base import UniverseSource

log = logging.getLogger(__name__)
TTL = timedelta(days=7)
SicLookup = Callable[[str], int | None]


@dataclass
class RefreshReport:
    fetched: int = 0
    skipped: int = 0
    failed: int = 0
    rows: int = 0


def _now() -> datetime:
    return datetime.now(timezone.utc)


def default_years(n: int, today: datetime | None = None) -> list[int]:
    """The last n complete calendar years (frames for the current year are still filling)."""
    y = (today or _now()).year - 1
    return list(range(y - n + 1, y + 1))


def refresh(source: UniverseSource, repo: UniverseRepository, years: list[int], *, force: bool = False,
            ttl: timedelta = TTL, now: Callable[[], datetime] = _now) -> RefreshReport:
    """Idempotent and resumable: each job is stored with its done-marker in one transaction; a rerun skips fresh jobs."""
    rep = RefreshReport()
    for job in source.jobs(years):
        done = repo.fetched_at(source.market, source.source, job)
        if not force and done is not None and now() - done < ttl:
            rep.skipped += 1
            continue
        try:
            facts, entities = source.fetch(job)
        except DataError as e:  # keep going; the job stays unmarked and is retried on the next run
            log.warning("universe job %s failed: %s", job.key, e)
            rep.failed += 1
            continue
        rep.rows += repo.save_job(source.market, source.source, job, facts, entities, now())
        rep.fetched += 1
    return rep


def distribution(repo: UniverseRepository, metric: str, *, bucket: str | None = None, sic2: int | None = None,
                 market: str = "US", min_n: int = 10) -> baserates.Distribution:
    """Base-rate distribution for (metric, start-year size bucket, 2-digit SIC) from the stored universe."""
    if metric not in baserates.METRICS:  # fail before reading the table
        raise ValueError(f"unknown metric {metric!r}; one of {sorted(baserates.METRICS)}")
    data = baserates.panel(repo.facts(market, baserates.TAGS))
    sic = repo.sic_codes(market) if sic2 is not None else {}
    return baserates.distribution(metric, data, sic, bucket=bucket, sic2=sic2, min_n=min_n)


def enrich_sic(repo: UniverseRepository, market: str, lookup: SicLookup, limit: int) -> int:
    """Fill SIC codes for up to `limit` entities (one submissions request each). Returns how many were looked up."""
    done = 0
    for eid in repo.entities_without_sic(market, limit):
        try:
            sic = lookup(eid)
        except DataError as e:
            log.warning("SIC lookup %s failed: %s", eid, e)
            continue
        repo.set_sic(market, eid, sic)
        done += 1
    return done
