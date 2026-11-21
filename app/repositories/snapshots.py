"""Snapshot repository (ADR 019): all SQL for the snapshots table. Returns pydantic models; JSON columns are
re-validated on read so nothing untyped leaves this module."""
import json
import sqlite3
from collections.abc import Callable
from typing import Literal

from pydantic import BaseModel, TypeAdapter

from app.core import db
from app.engine.assumption_upgrades import upgrade
from app.engine.residual_income import RIAssumptions
from app.engine.schemas import Assumptions

SnapshotAssumptions = Assumptions | RIAssumptions
_assumptions = TypeAdapter(SnapshotAssumptions)

JsonScalar = str | int | float | bool | None


class SnapshotRecord(BaseModel):
    id: str
    user_id: str = "local"
    ticker: str
    kind: Literal["manual", "auto"] = "manual"
    label: str | None = None
    note: str | None = None
    assumptions: SnapshotAssumptions
    assumptions_version: int
    data_version: str
    engine_version: str
    price: float | None = None
    price_as_of: str | None = None
    value_per_share: float
    inputs_digest: dict[str, JsonScalar]
    created_at: str


_COLS = ("id", "user_id", "ticker", "kind", "label", "note", "assumptions_json", "assumptions_version", "data_version",
         "engine_version", "price", "price_as_of", "value_per_share", "inputs_digest_json", "created_at")


class SnapshotRepository:
    def __init__(self, connect: Callable[[], sqlite3.Connection] = db.connection) -> None:
        self._connect = connect

    def add(self, s: SnapshotRecord) -> SnapshotRecord:
        row = (s.id, s.user_id, s.ticker, s.kind, s.label, s.note, s.assumptions.model_dump_json(), s.assumptions_version,
               s.data_version, s.engine_version, s.price, s.price_as_of, s.value_per_share, json.dumps(s.inputs_digest),
               s.created_at)
        con = self._connect()
        try:
            con.execute(f"INSERT INTO snapshots ({', '.join(_COLS)}) VALUES ({', '.join('?' * len(_COLS))})", row)
        finally:
            con.close()
        return s

    def list_for(self, ticker: str, user_id: str = "local", limit: int = 50) -> list[SnapshotRecord]:
        con = self._connect()
        try:
            rows = con.execute(f"SELECT {', '.join(_COLS)} FROM snapshots WHERE user_id = ? AND ticker = ? "
                               "ORDER BY created_at DESC, rowid DESC LIMIT ?", (user_id, ticker, limit)).fetchall()
        finally:
            con.close()
        return [self._read(r) for r in rows]

    def get(self, snapshot_id: str, user_id: str = "local") -> SnapshotRecord | None:
        con = self._connect()
        try:
            r = con.execute(f"SELECT {', '.join(_COLS)} FROM snapshots WHERE id = ? AND user_id = ?", (snapshot_id, user_id)).fetchone()
        finally:
            con.close()
        return self._read(r) if r else None

    @staticmethod
    def _read(r: sqlite3.Row) -> SnapshotRecord:
        d = {k: r[k] for k in _COLS if not k.endswith("_json")}
        return SnapshotRecord(**d, assumptions=_assumptions.validate_python(upgrade(json.loads(r["assumptions_json"]), r["assumptions_version"])),
                              inputs_digest=json.loads(r["inputs_digest_json"]))
