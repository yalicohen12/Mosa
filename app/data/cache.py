"""SQLite + raw-file cache. Single user, local."""
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS company (ticker TEXT PRIMARY KEY, cik INTEGER NOT NULL, name TEXT, sic INTEGER, resolved_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS raw_cache (key TEXT PRIMARY KEY, path TEXT NOT NULL, etag TEXT, fetched_at TEXT NOT NULL, latest_filed TEXT);
CREATE TABLE IF NOT EXISTS fundamentals (ticker TEXT PRIMARY KEY, payload TEXT NOT NULL, latest_filing TEXT NOT NULL, normalizer_version INTEGER NOT NULL, as_of TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS price_bar (ticker TEXT, date TEXT, open REAL, high REAL, low REAL, close REAL, adj_close REAL, volume REAL, PRIMARY KEY (ticker, date));
CREATE TABLE IF NOT EXISTS price_meta (ticker TEXT PRIMARY KEY, splits TEXT, dividends TEXT, sector TEXT, industry TEXT, market_cap REAL, fetched_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS macro (key TEXT PRIMARY KEY, value REAL, as_of TEXT, fetched_at TEXT);
CREATE TABLE IF NOT EXISTS damodaran_industry (name TEXT PRIMARY KEY, data TEXT NOT NULL, year INT);
"""
# ponytail: the spec's `period` table (queryable copy for peers) is skipped; the Fundamentals JSON has the periods. Add for peer screening.


def now() -> datetime:
    return datetime.now(timezone.utc)


def db() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(config.DATA_DIR / "cache.db")
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    return con


def raw_path(key: str) -> Path:
    p = config.DATA_DIR / "raw" / (key.replace(":", "/") + ".json")
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def put_raw(key: str, data: bytes, latest_filed: str | None = None) -> None:
    p = raw_path(key)
    p.write_bytes(data)
    with db() as con:
        con.execute("INSERT OR REPLACE INTO raw_cache VALUES (?,?,?,?,?)",
                    (key, str(p), None, now().isoformat(), latest_filed))


def get_raw(key: str) -> bytes | None:
    p = raw_path(key)
    return p.read_bytes() if p.exists() else None


def age(key: str) -> timedelta | None:
    """Time since the raw entry was fetched, or None if absent."""
    with db() as con:
        r = con.execute("SELECT fetched_at FROM raw_cache WHERE key=?", (key,)).fetchone()
    return now() - datetime.fromisoformat(r[0]) if r else None


def is_fresh(key: str, ttl: timedelta) -> bool:
    a = age(key)
    return a is not None and a < ttl


def touch(key: str) -> None:
    """Mark a raw entry as freshly checked without re-downloading it (upstream reported no change)."""
    with db() as con:
        con.execute("UPDATE raw_cache SET fetched_at=? WHERE key=?", (now().isoformat(), key))


def marker(key: str) -> str | None:
    """Change marker stored with a raw entry (for companyfacts: the newest financial-filing accession it contains)."""
    with db() as con:
        r = con.execute("SELECT latest_filed FROM raw_cache WHERE key=?", (key,)).fetchone()
    return r[0] if r else None


def set_marker(key: str, value: str | None) -> None:
    with db() as con:
        con.execute("UPDATE raw_cache SET latest_filed=? WHERE key=?", (value, key))
