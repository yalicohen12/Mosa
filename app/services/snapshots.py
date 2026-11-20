"""Snapshot service (ADR 019): business rules for saving "what I thought on date X". No FastAPI, no SQL.

The server always recomputes the value from the submitted assumptions; a client never sends values."""
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Protocol

from app.engine.schemas import ASSUMPTIONS_VERSION
from app.repositories.snapshots import JsonScalar, SnapshotAssumptions, SnapshotRecord


@dataclass(frozen=True)
class Valued:
    value_per_share: float
    price: float | None
    price_as_of: str | None
    data_version: str
    inputs_digest: dict[str, JsonScalar]


class Valuator(Protocol):
    def value(self, ticker: str, assumptions: SnapshotAssumptions) -> Valued: ...


class SnapshotStore(Protocol):
    def add(self, s: SnapshotRecord) -> SnapshotRecord: ...
    def list_for(self, ticker: str, user_id: str = "local", limit: int = 50) -> list[SnapshotRecord]: ...


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class SnapshotService:
    def __init__(self, store: SnapshotStore, valuator: Valuator, engine_version: str,
                 clock: Callable[[], str] = _now, new_id: Callable[[], str] = lambda: uuid.uuid4().hex) -> None:
        self._store, self._valuator, self._engine_version = store, valuator, engine_version
        self._clock, self._new_id = clock, new_id

    def create(self, ticker: str, assumptions: SnapshotAssumptions, label: str | None = None, note: str | None = None,
               user_id: str = "local") -> SnapshotRecord:
        t = ticker.upper()
        v = self._valuator.value(t, assumptions)
        rec = SnapshotRecord(id=self._new_id(), user_id=user_id, ticker=t, kind="manual", label=label or None, note=note or None,
                             assumptions=assumptions, assumptions_version=ASSUMPTIONS_VERSION, data_version=v.data_version,
                             engine_version=self._engine_version, price=v.price, price_as_of=v.price_as_of,
                             value_per_share=v.value_per_share, inputs_digest=v.inputs_digest, created_at=self._clock())
        return self._store.add(rec)

    def list(self, ticker: str, limit: int = 50, user_id: str = "local") -> list[SnapshotRecord]:
        return self._store.list_for(ticker.upper(), user_id, limit)
