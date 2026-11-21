"""Peer-override repository (ADR 018/019): the user's custom peer sets in mosa.db (table peer_overrides).

Replaces DATA_DIR/peers.json. On first use after an upgrade, a legacy peers.json is imported (rows already in the table
win) and renamed to peers.json.imported, so the user's peer sets survive and the import never runs twice."""
import json
import sqlite3
from collections.abc import Callable
from datetime import datetime, timezone

from app import config
from app.core import db

LEGACY_FILE = "peers.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class PeerOverrideRepository:
    def __init__(self, connect: Callable[[], sqlite3.Connection] = db.connection) -> None:
        self._connect = connect

    def _import_legacy(self, con: sqlite3.Connection) -> None:
        path = config.DATA_DIR / LEGACY_FILE
        if not path.exists():
            return
        try:
            legacy = json.loads(path.read_text())
        except (OSError, ValueError):
            return  # unreadable: leave the file for the user, never block the request
        rows = [(t.upper(), json.dumps([str(s) for s in v]), _now()) for t, v in legacy.items() if isinstance(v, list) and v]
        con.execute("BEGIN")
        con.executemany("INSERT OR IGNORE INTO peer_overrides (user_id, ticker, peers_json, updated_at) VALUES ('local', ?, ?, ?)", rows)
        con.execute("COMMIT")
        path.rename(path.with_name(LEGACY_FILE + ".imported"))

    def get(self, ticker: str, user_id: str = "local") -> list[str] | None:
        con = self._connect()
        try:
            self._import_legacy(con)
            row = con.execute("SELECT peers_json FROM peer_overrides WHERE user_id=? AND ticker=?", (user_id, ticker.upper())).fetchone()
        finally:
            con.close()
        return [str(s) for s in json.loads(row["peers_json"])] if row else None

    def set(self, ticker: str, peers: list[str] | None, user_id: str = "local") -> None:
        """None or empty deletes the override (back to the default set)."""
        con = self._connect()
        try:
            self._import_legacy(con)
            if peers:
                con.execute("INSERT INTO peer_overrides (user_id, ticker, peers_json, updated_at) VALUES (?, ?, ?, ?) "
                            "ON CONFLICT (user_id, ticker) DO UPDATE SET peers_json=excluded.peers_json, updated_at=excluded.updated_at",
                            (user_id, ticker.upper(), json.dumps(peers), _now()))
            else:
                con.execute("DELETE FROM peer_overrides WHERE user_id=? AND ticker=?", (user_id, ticker.upper()))
        finally:
            con.close()
