"""Universe storage (ADR 016). Lives in the rebuildable cache DB (`cache.db`): it is derived public data, not user state."""
import sqlite3
from collections.abc import Callable, Iterable
from datetime import datetime

from app.data import cache
from app.universe.models import Entity, Fact, FrameJob

SCHEMA = """
CREATE TABLE IF NOT EXISTS universe_fact (
  market TEXT NOT NULL, entity_id TEXT NOT NULL, tag TEXT NOT NULL, period TEXT NOT NULL,
  source TEXT NOT NULL, taxonomy TEXT NOT NULL, value REAL NOT NULL, unit TEXT NOT NULL, currency TEXT,
  period_end TEXT, accession TEXT,
  PRIMARY KEY (market, entity_id, tag, period));
CREATE INDEX IF NOT EXISTS universe_fact_tag ON universe_fact (market, tag, period);
CREATE TABLE IF NOT EXISTS universe_entity (
  market TEXT NOT NULL, entity_id TEXT NOT NULL, name TEXT, location TEXT, sic INTEGER,
  PRIMARY KEY (market, entity_id));
CREATE TABLE IF NOT EXISTS universe_fetch (
  market TEXT NOT NULL, source TEXT NOT NULL, job TEXT NOT NULL, rows INTEGER NOT NULL, fetched_at TEXT NOT NULL,
  PRIMARY KEY (market, source, job));
"""
UNKNOWN_SIC = -1  # looked up, filer has no SIC

Connect = Callable[[], sqlite3.Connection]


class UniverseRepository:
    def __init__(self, connect: Connect = cache.db):
        self._connect = connect

    def _db(self) -> sqlite3.Connection:
        con = self._connect()
        con.executescript(SCHEMA)
        return con

    def fetched_at(self, market: str, source: str, job: FrameJob) -> datetime | None:
        with self._db() as con:
            r = con.execute("SELECT fetched_at FROM universe_fetch WHERE market=? AND source=? AND job=?",
                            (market, source, job.key)).fetchone()
        return datetime.fromisoformat(r[0]) if r else None

    def save_job(self, market: str, source: str, job: FrameJob, facts: Iterable[Fact], entities: Iterable[Entity], at: datetime) -> int:
        """Store one job's rows and mark it done in a single transaction, so an interrupted run resumes cleanly."""
        rows = [(f.market, f.entity_id, f.tag, f.period, f.source, f.taxonomy, f.value, f.unit, f.currency, f.period_end, f.accession)
                for f in facts]
        with self._db() as con:
            con.executemany("INSERT OR REPLACE INTO universe_fact VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
            con.executemany(  # refresh name and location, keep a known SIC
                "INSERT INTO universe_entity (market, entity_id, name, location) VALUES (?,?,?,?) "
                "ON CONFLICT (market, entity_id) DO UPDATE SET name=excluded.name, location=excluded.location",
                [(e.market, e.entity_id, e.name, e.location) for e in entities])
            con.execute("INSERT OR REPLACE INTO universe_fetch VALUES (?,?,?,?,?)", (market, source, job.key, len(rows), at.isoformat()))
        return len(rows)

    def entities_without_sic(self, market: str, limit: int) -> list[str]:
        with self._db() as con:
            rows = con.execute("SELECT entity_id FROM universe_entity WHERE market=? AND sic IS NULL ORDER BY entity_id LIMIT ?",
                               (market, limit)).fetchall()
        return [r[0] for r in rows]

    def set_sic(self, market: str, entity_id: str, sic: int | None) -> None:
        with self._db() as con:
            con.execute("UPDATE universe_entity SET sic=? WHERE market=? AND entity_id=?",
                        (UNKNOWN_SIC if sic is None else sic, market, entity_id))

    def facts(self, market: str, tags: list[str]) -> list[tuple[str, str, str, float]]:
        """(entity_id, tag, period, value) for the given tags."""
        marks = ",".join("?" * len(tags))
        with self._db() as con:
            return con.execute(f"SELECT entity_id, tag, period, value FROM universe_fact WHERE market=? AND tag IN ({marks})",
                               (market, *tags)).fetchall()

    def sic_codes(self, market: str) -> dict[str, int]:
        """entity_id -> SIC for entities with a known SIC."""
        with self._db() as con:
            rows = con.execute("SELECT entity_id, sic FROM universe_entity WHERE market=? AND sic IS NOT NULL AND sic >= 0",
                               (market,)).fetchall()
        return dict(rows)

    def counts(self, market: str) -> dict[str, int]:
        with self._db() as con:
            return {name: con.execute(f"SELECT COUNT(*) FROM {table} WHERE market=?", (market,)).fetchone()[0]
                    for name, table in (("facts", "universe_fact"), ("entities", "universe_entity"), ("jobs", "universe_fetch"))}

    def version(self, market: str) -> tuple[int, str | None, int]:
        """(jobs stored, latest fetch time, entities with a looked-up SIC): changes whenever a refresh or SIC fill lands."""
        with self._db() as con:
            jobs, last = con.execute("SELECT COUNT(*), MAX(fetched_at) FROM universe_fetch WHERE market=?", (market,)).fetchone()
            sic = con.execute("SELECT COUNT(*) FROM universe_entity WHERE market=? AND sic IS NOT NULL", (market,)).fetchone()[0]
        return int(jobs), last, int(sic)

