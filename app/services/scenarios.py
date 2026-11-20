"""Scenario service (ADR 019): rules for named, editable assumption sets ("my bull case"). No FastAPI, no SQL.

Names are trimmed and must be unique per user and ticker (case-sensitive, as stored); a clash raises DuplicateName,
which the controller maps to 409. Renaming to the scenario's own name is a no-op, not a clash."""
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Protocol

from app.engine.schemas import ASSUMPTIONS_VERSION
from app.repositories.scenarios import ScenarioRecord
from app.repositories.snapshots import SnapshotAssumptions


class ScenarioNotFound(Exception):
    pass


class InvalidName(ValueError):
    pass


class ScenarioStore(Protocol):
    def add(self, s: ScenarioRecord) -> ScenarioRecord: ...
    def get(self, scenario_id: str, user_id: str = "local") -> ScenarioRecord | None: ...
    def list_for(self, ticker: str, user_id: str = "local") -> list[ScenarioRecord]: ...
    def update(self, s: ScenarioRecord) -> ScenarioRecord: ...
    def delete(self, scenario_id: str, user_id: str = "local") -> bool: ...


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _clean(name: str) -> str:
    n = " ".join(name.split())
    if not 1 <= len(n) <= 80:
        raise InvalidName("name must be 1-80 characters")
    return n


class ScenarioService:
    def __init__(self, store: ScenarioStore, clock: Callable[[], str] = _now,
                 new_id: Callable[[], str] = lambda: uuid.uuid4().hex) -> None:
        self._store, self._clock, self._new_id = store, clock, new_id

    def create(self, ticker: str, name: str, assumptions: SnapshotAssumptions, user_id: str = "local") -> ScenarioRecord:
        now = self._clock()
        return self._store.add(ScenarioRecord(id=self._new_id(), user_id=user_id, ticker=ticker.upper(), name=_clean(name),
                                              assumptions=assumptions, assumptions_version=ASSUMPTIONS_VERSION,
                                              created_at=now, updated_at=now))

    def list(self, ticker: str, user_id: str = "local") -> list[ScenarioRecord]:
        return self._store.list_for(ticker.upper(), user_id)

    def get(self, scenario_id: str, user_id: str = "local") -> ScenarioRecord:
        s = self._store.get(scenario_id, user_id)
        if s is None:
            raise ScenarioNotFound(scenario_id)
        return s

    def update(self, scenario_id: str, name: str | None = None, assumptions: SnapshotAssumptions | None = None,
               user_id: str = "local") -> ScenarioRecord:
        cur = self.get(scenario_id, user_id)
        changes: dict[str, object] = {"updated_at": self._clock()}
        if name is not None:
            changes["name"] = _clean(name)
        if assumptions is not None:
            changes["assumptions"] = assumptions
            changes["assumptions_version"] = ASSUMPTIONS_VERSION
        return self._store.update(cur.model_copy(update=changes))

    def delete(self, scenario_id: str, user_id: str = "local") -> None:
        if not self._store.delete(scenario_id, user_id):
            raise ScenarioNotFound(scenario_id)
