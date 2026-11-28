import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import config
from app.core import db
from app.main import app

TABLES = {"scenarios", "snapshots", "watchlists", "watchlist_items", "peer_overrides", "valuation_rows", "jobs"}
USER_TABLES = {"scenarios", "snapshots", "watchlists", "peer_overrides"}
SHIPPED = sorted(int(f.name[:4]) for f in db.MIGRATIONS_DIR.glob("[0-9][0-9][0-9][0-9]_*.sql"))  # every migration in the repo


def _tables(con: sqlite3.Connection) -> set[str]:
    return {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def test_fresh_start_creates_latest_schema(tmp_path):
    p = tmp_path / "mosa.db"
    applied = db.init(p)
    assert applied == SHIPPED and SHIPPED[0] == 1
    con = db.connect(p)
    assert TABLES | {"schema_migrations"} <= _tables(con)
    for t in USER_TABLES:  # ADR 012: user-owned rows default to the single local user
        cols = {r["name"]: r for r in con.execute(f"PRAGMA table_info({t})")}
        assert cols["user_id"]["notnull"] == 1 and cols["user_id"]["dflt_value"] == "'local'"
    assert con.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert con.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_idempotent(tmp_path):
    p = tmp_path / "mosa.db"
    db.init(p)
    assert db.init(p) == []
    assert db.connect(p).execute("SELECT count(*) FROM schema_migrations").fetchone()[0] == len(SHIPPED)


def _dir(tmp_path, files: dict[str, str]):
    d = tmp_path / "migrations"
    d.mkdir(exist_ok=True)
    for name, sql in files.items():
        (d / name).write_text(sql)
    return d


def test_edited_applied_migration_is_refused(tmp_path):
    d = _dir(tmp_path, {"0001_a.sql": "CREATE TABLE a (x INTEGER);"})
    con = db.connect(tmp_path / "t.db")
    db.migrate(con, d)
    (d / "0001_a.sql").write_text("CREATE TABLE a (x INTEGER, y INTEGER);")
    with pytest.raises(db.MigrationError, match="edited after it was applied"):
        db.migrate(con, d)


def test_failed_migration_rolls_back_and_backup_taken(tmp_path):
    d = _dir(tmp_path, {"0001_a.sql": "CREATE TABLE a (x INTEGER); INSERT INTO a VALUES (1);"})
    con = db.connect(tmp_path / "t.db")
    db.migrate(con, d)
    _dir(tmp_path, {"0002_b.sql": "CREATE TABLE b (x INTEGER); INSERT INTO nope VALUES (1);"})
    with pytest.raises(db.MigrationError, match="0002_b.sql failed"):
        db.migrate(con, d, backup_dir=tmp_path)
    assert "b" not in _tables(con)  # whole file rolled back
    assert con.execute("SELECT max(version) FROM schema_migrations").fetchone()[0] == 1
    backup = sqlite3.connect(tmp_path / "mosa.db.pre-0002")
    assert backup.execute("SELECT x FROM a").fetchone()[0] == 1  # user data copied before the schema change


def test_bad_file_name_rejected(tmp_path):
    d = _dir(tmp_path, {"1_bad.sql": "SELECT 1;"})
    with pytest.raises(db.MigrationError, match="bad migration file name"):
        db.migrate(db.connect(tmp_path / "t.db"), d)


def test_user_table_constraints(tmp_path):
    p = tmp_path / "mosa.db"
    db.init(p)
    con = db.connect(p)
    with pytest.raises(sqlite3.IntegrityError):  # assumptions must be JSON
        con.execute("INSERT INTO scenarios (id, ticker, name, assumptions_json, assumptions_version, created_at, updated_at) "
                    "VALUES ('1', 'AAPL', 'x', 'not json', 1, 't', 't')")


def test_startup_creates_db_in_data_dir():
    with TestClient(app) as c:
        assert c.get("/api/health").status_code == 200
    assert (config.DATA_DIR / "mosa.db").exists()
    assert db.connection().execute("SELECT max(version) FROM schema_migrations").fetchone()[0] == SHIPPED[-1]
