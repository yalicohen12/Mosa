"""Scenario repository (ADR 019): all SQL for the scenarios table. Returns pydantic models and re-validates the
assumptions JSON on read, so nothing untyped leaves this module."""
import json
import sqlite3
from collections.abc import Callable

from pydantic import BaseModel

from app.core import db
from app.engine.assumption_upgrades import upgrade
from app.repositories.snapshots import SnapshotAssumptions, _assumptions


class DuplicateName(Exception):
    """A scenario with this name already exists for this user and ticker (UNIQUE (user_id, ticker, name))."""


class ScenarioRecord(BaseModel):
    id: str
    user_id: str = "local"
    ticker: str
    name: str
    assumptions: SnapshotAssumptions
    assumptions_version: int
    created_at: str
    updated_at: str


_COLS = ("id", "user_id", "ticker", "name", "assumptions_json", "assumptions_version", "created_at", "updated_at")


class ScenarioRepository:
    def __init__(self, connect: Callable[[], sqlite3.Connection] = db.connection) -> None:
        self._connect = connect

    def add(self, s: ScenarioRecord) -> ScenarioRecord:
        row = (s.id, s.user_id, s.ticker, s.name, s.assumptions.model_dump_json(), s.assumptions_version, s.created_at, s.updated_at)
        con = self._connect()
        try:
            con.execute(f"INSERT INTO scenarios ({', '.join(_COLS)}) VALUES ({', '.join('?' * len(_COLS))})", row)
        except sqlite3.IntegrityError as e:
            raise DuplicateName(s.name) from e
        finally:
            con.close()
        return s

    def get(self, scenario_id: str, user_id: str = "local") -> ScenarioRecord | None:
        con = self._connect()
        try:
            r = con.execute(f"SELECT {', '.join(_COLS)} FROM scenarios WHERE id = ? AND user_id = ?",
                            (scenario_id, user_id)).fetchone()
        finally:
            con.close()
        return self._read(r) if r else None

    def list_for(self, ticker: str, user_id: str = "local") -> list[ScenarioRecord]:
        con = self._connect()
        try:
            rows = con.execute(f"SELECT {', '.join(_COLS)} FROM scenarios WHERE user_id = ? AND ticker = ? "
                               "ORDER BY updated_at DESC, rowid DESC", (user_id, ticker)).fetchall()
        finally:
            con.close()
        return [self._read(r) for r in rows]

    def update(self, s: ScenarioRecord) -> ScenarioRecord:
        con = self._connect()
        try:
            con.execute("UPDATE scenarios SET name = ?, assumptions_json = ?, assumptions_version = ?, updated_at = ? "
                        "WHERE id = ? AND user_id = ?",
                        (s.name, s.assumptions.model_dump_json(), s.assumptions_version, s.updated_at, s.id, s.user_id))
        except sqlite3.IntegrityError as e:
            raise DuplicateName(s.name) from e
        finally:
            con.close()
        return s

    def delete(self, scenario_id: str, user_id: str = "local") -> bool:
        con = self._connect()
        try:
            n = con.execute("DELETE FROM scenarios WHERE id = ? AND user_id = ?", (scenario_id, user_id)).rowcount
        finally:
            con.close()
        return n > 0

    @staticmethod
    def _read(r: sqlite3.Row) -> ScenarioRecord:
        d = {k: r[k] for k in _COLS if not k.endswith("_json")}
        return ScenarioRecord(**d, assumptions=_assumptions.validate_python(upgrade(json.loads(r["assumptions_json"]), r["assumptions_version"])))
