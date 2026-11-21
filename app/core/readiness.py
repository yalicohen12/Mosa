"""Readiness (#43): can this process serve requests? Separate from /api/health, which only says it is running.

Required checks (any failure -> not ready, HTTP 503): DATA_DIR is writable, and mosa.db opens with every migration
applied. Advisory checks never fail readiness: without an SEC identity cached data still serves, only live SEC fetches fail.
"""
from __future__ import annotations

import sqlite3
import uuid
from dataclasses import dataclass

from app import config
from app.core import db


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    required: bool
    detail: str


def _data_dir() -> Check:
    d = config.DATA_DIR
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / f".ready-{uuid.uuid4().hex}"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as e:
        return Check("data_dir", False, True, f"{d} is not writable: {e.strerror or e}")
    return Check("data_dir", True, True, "writable")


def _database() -> Check:
    try:
        left = db.pending()
    except (sqlite3.Error, db.MigrationError) as e:
        return Check("database", False, True, f"mosa.db: {e}")
    if left:
        return Check("database", False, True, f"mosa.db has unapplied migrations: {', '.join(f'{v:04d}' for v in left)}")
    return Check("database", True, True, "mosa.db up to date")


def _sec_identity() -> Check:
    if config.sec_user_agent_configured():
        return Check("sec_identity", True, False, "configured")
    return Check("sec_identity", False, False, "SEC_USER_AGENT not set: cached data only, live SEC fetches will fail")


def checks() -> list[Check]:
    return [_data_dir(), _database(), _sec_identity()]


def is_ready(cs: list[Check]) -> bool:
    return all(c.ok for c in cs if c.required)
