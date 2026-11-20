"""Watchlist repository (ADR 019): all SQL for watchlists and watchlist_items. Returns pydantic models.

One default list per user for now (ADR 012: one user per install); the schema already allows several lists."""
import sqlite3
import uuid
from collections.abc import Callable

from pydantic import BaseModel

from app.core import db

DEFAULT_NAME = "Watchlist"


class WatchItemRecord(BaseModel):
    ticker: str
    added_at: str
    seen_filing: str | None = None
    last_snapshot_at: str | None = None
    last_snapshot_value: float | None = None


class WatchlistRepository:
    def __init__(self, connect: Callable[[], sqlite3.Connection] = db.connection) -> None:
        self._connect = connect

    def default_id(self, user_id: str, created_at: str) -> str:
        """The user's default list, created on first use."""
        con = self._connect()
        try:
            con.execute("INSERT OR IGNORE INTO watchlists (id, user_id, name, created_at) VALUES (?, ?, ?, ?)",
                        (uuid.uuid4().hex, user_id, DEFAULT_NAME, created_at))
            return con.execute("SELECT id FROM watchlists WHERE user_id = ? AND name = ?", (user_id, DEFAULT_NAME)).fetchone()["id"]
        finally:
            con.close()

    def add(self, watchlist_id: str, ticker: str, seen_filing: str | None, added_at: str) -> bool:
        """False when the ticker was already on the list (it keeps its original add time and seen filing)."""
        con = self._connect()
        try:
            pos = con.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM watchlist_items WHERE watchlist_id = ?", (watchlist_id,)).fetchone()[0]
            n = con.execute("INSERT OR IGNORE INTO watchlist_items (watchlist_id, ticker, position, added_at, seen_filing) "
                            "VALUES (?, ?, ?, ?, ?)", (watchlist_id, ticker, pos, added_at, seen_filing)).rowcount
        finally:
            con.close()
        return n > 0

    def remove(self, watchlist_id: str, ticker: str) -> bool:
        con = self._connect()
        try:
            n = con.execute("DELETE FROM watchlist_items WHERE watchlist_id = ? AND ticker = ?", (watchlist_id, ticker)).rowcount
        finally:
            con.close()
        return n > 0

    def set_seen(self, watchlist_id: str, ticker: str, seen_filing: str | None) -> bool:
        con = self._connect()
        try:
            n = con.execute("UPDATE watchlist_items SET seen_filing = ? WHERE watchlist_id = ? AND ticker = ?",
                            (seen_filing, watchlist_id, ticker)).rowcount
        finally:
            con.close()
        return n > 0

    def count(self, watchlist_id: str) -> int:
        con = self._connect()
        try:
            return con.execute("SELECT COUNT(*) FROM watchlist_items WHERE watchlist_id = ?", (watchlist_id,)).fetchone()[0]
        finally:
            con.close()

    def items(self, watchlist_id: str, user_id: str) -> list[WatchItemRecord]:
        """Items in list order, each with the user's latest snapshot for that ticker (if any)."""
        con = self._connect()
        try:
            rows = con.execute(
                """SELECT i.ticker, i.added_at, i.seen_filing, s.created_at AS last_snapshot_at, s.value_per_share AS last_snapshot_value
                   FROM watchlist_items i
                   LEFT JOIN snapshots s ON s.rowid = (
                       SELECT rowid FROM snapshots WHERE user_id = ? AND ticker = i.ticker ORDER BY created_at DESC, rowid DESC LIMIT 1)
                   WHERE i.watchlist_id = ? ORDER BY i.position, i.added_at""", (user_id, watchlist_id)).fetchall()
        finally:
            con.close()
        return [WatchItemRecord(**dict(r)) for r in rows]
