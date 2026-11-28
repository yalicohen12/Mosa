"""Settings repository (ADR 019): all SQL for user_settings. Values are opaque JSON here; services validate them."""
import json
import sqlite3
from collections.abc import Callable

from app.core import db


class SettingsRepository:
    def __init__(self, connect: Callable[[], sqlite3.Connection] = db.connection) -> None:
        self._connect = connect

    def get(self, user_id: str, key: str) -> object | None:
        con = self._connect()
        try:
            row = con.execute("SELECT value_json FROM user_settings WHERE user_id = ? AND key = ?", (user_id, key)).fetchone()
        finally:
            con.close()
        return None if row is None else json.loads(row["value_json"])

    def put(self, user_id: str, key: str, value: object, updated_at: str) -> None:
        con = self._connect()
        try:
            con.execute("INSERT INTO user_settings (user_id, key, value_json, updated_at) VALUES (?, ?, ?, ?) "
                        "ON CONFLICT (user_id, key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at",
                        (user_id, key, json.dumps(value), updated_at))
        finally:
            con.close()

    def delete(self, user_id: str, key: str) -> bool:
        con = self._connect()
        try:
            n = con.execute("DELETE FROM user_settings WHERE user_id = ? AND key = ?", (user_id, key)).rowcount
        finally:
            con.close()
        return n > 0
