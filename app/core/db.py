"""User-state database (DATA_DIR/mosa.db, ADR 018): connection setup and a plain-SQL migration runner.

Kept apart from the rebuildable cache.db so clearing the cache can never delete a user's work.
Migrations are app/db/migrations/NNNN_name.sql, applied in order, one transaction per file, recorded with a sha256
checksum in schema_migrations; editing an applied file is refused at startup.
"""
import hashlib
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

from app import config

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "db" / "migrations"
_NAME = re.compile(r"^(\d{4})_([a-z0-9_]+)\.sql$")
_migrated: set[Path] = set()


class MigrationError(RuntimeError):
    pass


def db_path() -> Path:
    return config.DATA_DIR / "mosa.db"


def connect(path: Path) -> sqlite3.Connection:
    """Autocommit connection (transactions are explicit) with WAL, foreign keys and a busy timeout."""
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=5000")
    return con


def _files(directory: Path) -> list[tuple[int, str, str, str]]:
    """-> [(version, name, sql, checksum)] sorted by version; rejects bad names and duplicate versions."""
    out: dict[int, tuple[int, str, str, str]] = {}
    for f in sorted(directory.glob("*.sql")):
        m = _NAME.match(f.name)
        if not m:
            raise MigrationError(f"bad migration file name {f.name!r} (expected NNNN_name.sql)")
        v = int(m.group(1))
        if v in out:
            raise MigrationError(f"duplicate migration version {v:04d}")
        sql = f.read_text()
        out[v] = (v, m.group(2), sql, hashlib.sha256(sql.encode()).hexdigest())
    return [out[v] for v in sorted(out)]


def migrate(con: sqlite3.Connection, directory: Path = MIGRATIONS_DIR, backup_dir: Path | None = None) -> list[int]:
    """Apply pending migrations; returns the versions applied. Raises MigrationError if an applied file changed."""
    con.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, "
                "checksum TEXT NOT NULL, applied_at TEXT NOT NULL)")
    applied = {r["version"]: r["checksum"] for r in con.execute("SELECT version, checksum FROM schema_migrations")}
    files = _files(directory)
    for v, name, _, checksum in files:
        if v in applied and applied[v] != checksum:
            raise MigrationError(f"migration {v:04d}_{name}.sql was edited after it was applied; add a new migration instead")
    pending = [f for f in files if f[0] not in applied]
    if pending and applied and backup_dir is not None:  # keep a copy of real user data before changing its schema
        dst = sqlite3.connect(backup_dir / f"mosa.db.pre-{pending[0][0]:04d}")
        con.backup(dst)
        dst.close()
    for v, name, sql, checksum in pending:
        now = datetime.now(UTC).isoformat(timespec="seconds")
        try:
            # the inlined values are controlled (int, [a-z0-9_] name, hex digest, ISO time), so this is injection-safe
            con.executescript(f"BEGIN IMMEDIATE;\n{sql}\n;INSERT INTO schema_migrations VALUES "
                              f"({v}, '{name}', '{checksum}', '{now}');\nCOMMIT;")
        except sqlite3.Error as e:
            if con.in_transaction:
                con.execute("ROLLBACK")
            raise MigrationError(f"migration {v:04d}_{name}.sql failed: {e}") from e
    return [p[0] for p in pending]


def pending(path: Path | None = None, directory: Path = MIGRATIONS_DIR) -> list[int]:
    """Migration versions not yet applied to `path` (read-only; a missing database counts every migration as pending)."""
    path = path or db_path()
    files = [f[0] for f in _files(directory)]
    if not path.exists():
        return files
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        has = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'").fetchone()
        done = {r[0] for r in con.execute("SELECT version FROM schema_migrations")} if has else set()
    finally:
        con.close()
    return [v for v in files if v not in done]


def init(path: Path | None = None) -> list[int]:
    """Create or upgrade mosa.db (called at startup and by `python -m app.db migrate`)."""
    path = path or db_path()
    con = connect(path)
    try:
        applied = migrate(con, backup_dir=path.parent)
    finally:
        con.close()
    _migrated.add(path)
    return applied


def connection() -> sqlite3.Connection:
    """A connection to an up-to-date mosa.db; migrates on first use of a path (tests switch DATA_DIR per test)."""
    path = db_path()
    if path not in _migrated:
        init(path)
    return connect(path)
