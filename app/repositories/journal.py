"""Decision journal repository (ADR 019): all SQL for journal_entries. Returns pydantic models."""
import sqlite3
from collections.abc import Callable

from pydantic import BaseModel

from app.core import db


class JournalRecord(BaseModel):
    id: str
    user_id: str = "local"
    ticker: str
    thesis: str
    probability: float
    review_date: str             # ISO date
    price_at_entry: float | None = None
    value_at_entry: float | None = None
    mc_p10: float | None = None
    mc_p90: float | None = None
    outcome: bool | None = None  # set by the user: did the thesis hold?
    resolved_at: str | None = None
    price_at_review: float | None = None  # split-adjusted to the entry's share basis
    band_hit: bool | None = None          # price at review inside the entry's P10-P90 band
    created_at: str


_COLS = ("id", "user_id", "ticker", "thesis", "probability", "review_date", "price_at_entry", "value_at_entry", "mc_p10",
         "mc_p90", "outcome", "resolved_at", "price_at_review", "band_hit", "created_at")


def _bool(v: object) -> bool | None:
    return None if v is None else bool(v)


def _row(r: sqlite3.Row) -> JournalRecord:
    d = {k: r[k] for k in _COLS}
    d["outcome"], d["band_hit"] = _bool(d["outcome"]), _bool(d["band_hit"])
    return JournalRecord.model_validate(d)


class JournalRepository:
    def __init__(self, connect: Callable[[], sqlite3.Connection] = db.connection) -> None:
        self._connect = connect

    def add(self, e: JournalRecord) -> JournalRecord:
        vals = e.model_dump()
        con = self._connect()
        try:
            con.execute(f"INSERT INTO journal_entries ({', '.join(_COLS)}) VALUES ({', '.join('?' * len(_COLS))})",
                        tuple(vals[k] for k in _COLS))
        finally:
            con.close()
        return e

    def get(self, entry_id: str, user_id: str = "local") -> JournalRecord | None:
        con = self._connect()
        try:
            r = con.execute(f"SELECT {', '.join(_COLS)} FROM journal_entries WHERE id = ? AND user_id = ?", (entry_id, user_id)).fetchone()
        finally:
            con.close()
        return None if r is None else _row(r)

    def list(self, user_id: str = "local", ticker: str | None = None) -> list[JournalRecord]:
        q = f"SELECT {', '.join(_COLS)} FROM journal_entries WHERE user_id = ?"
        args: tuple[str, ...] = (user_id,)
        if ticker:
            q, args = q + " AND ticker = ?", (user_id, ticker)
        con = self._connect()
        try:
            return [_row(r) for r in con.execute(q + " ORDER BY created_at DESC", args)]
        finally:
            con.close()

    def update(self, e: JournalRecord) -> JournalRecord:
        con = self._connect()
        try:
            con.execute("UPDATE journal_entries SET outcome = ?, resolved_at = ?, price_at_review = ?, band_hit = ? "
                        "WHERE id = ? AND user_id = ?",
                        (None if e.outcome is None else int(e.outcome), e.resolved_at, e.price_at_review,
                         None if e.band_hit is None else int(e.band_hit), e.id, e.user_id))
        finally:
            con.close()
        return e

    def delete(self, entry_id: str, user_id: str = "local") -> bool:
        con = self._connect()
        try:
            n = con.execute("DELETE FROM journal_entries WHERE id = ? AND user_id = ?", (entry_id, user_id)).rowcount
        finally:
            con.close()
        return n > 0
