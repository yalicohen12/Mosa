"""Re-run a snapshot on today's data and explain the change (issue #15). No FastAPI, no SQL.

Your thesis (the snapshot's assumptions) is kept; only facts change. The waterfall goes from the value stored in the
snapshot to the value the same thesis gives today:
  1. model    - Mosa's engine/model changed since the snapshot (same inputs, today's code); usually 0
  2. data     - new filings: revenue base, debt and cash, share count (book value and shares for banks)
  3. macro    - today's risk-free rate and equity risk premium
The steps sum exactly to now - then. Separately: the margin-of-safety change split into a value effect and a price
effect, and what today's default assumptions would say (for comparison, not part of the waterfall)."""
import math
from dataclasses import MISSING, dataclass, fields
from typing import Literal, Protocol

from app.engine import attribution as attr
from app.engine import residual_income as ri_eng
from app.engine.dcf import value
from app.engine.inputs import BaseInputs
from app.engine.residual_income import RIAssumptions, RIBase
from app.engine.schemas import Assumptions
from app.repositories.snapshots import SnapshotAssumptions, SnapshotRecord


@dataclass(frozen=True)
class Current:
    model: Literal["dcf", "ri"]
    base: BaseInputs | RIBase
    defaults: SnapshotAssumptions  # today's Base-scenario defaults (also the source of today's market inputs)
    price: float | None
    price_as_of: str | None
    data_version: str


class CurrentData(Protocol):
    def current(self, ticker: str) -> Current: ...


class SnapshotReader(Protocol):
    def get(self, snapshot_id: str, user_id: str = "local") -> SnapshotRecord | None: ...


class SnapshotNotFound(Exception):
    pass


class CannotRerun(Exception):
    pass


@dataclass(frozen=True)
class Rerun:
    snapshot: SnapshotRecord
    value_now: float
    price_now: float | None
    price_as_of: str | None
    data_version_now: str
    steps: list[attr.Step]
    skipped: list[str]
    mos_then: float | None
    mos_now: float | None
    mos_value_effect: float | None
    mos_price_effect: float | None
    defaults_value_now: float
    notes: list[str]


def _dcf(b: BaseInputs, a: Assumptions) -> float:
    return float(value(b, a, reverse=False).value_per_share)


def _ri(b: RIBase, a: RIAssumptions) -> float:
    return float(ri_eng.ri_value(b, a, reverse=False).value_per_share)


def _normalizer(data_version: str) -> str:
    return data_version.split(":", 1)[0]


class RerunService:
    def __init__(self, snapshots: SnapshotReader, data: CurrentData) -> None:
        self._snapshots, self._data = snapshots, data

    def rerun(self, snapshot_id: str, user_id: str = "local") -> Rerun:
        s = self._snapshots.get(snapshot_id, user_id)
        if s is None:
            raise SnapshotNotFound(snapshot_id)
        cur = self._data.current(s.ticker)
        is_ri = cur.model == "ri"
        if is_ri != isinstance(s.assumptions, RIAssumptions) or not isinstance(cur.defaults, type(s.assumptions)):
            raise CannotRerun(f"{s.ticker} changed valuation model since this snapshot; it can't be re-run")
        kind = type(cur.base)
        names = {f.name for f in fields(kind)} - {"warnings"}
        stored = {k: v for k, v in s.inputs_digest.items() if k in names}
        missing = {f.name for f in fields(kind) if f.name in names and f.name not in stored
                   and f.default is MISSING and f.default_factory is MISSING}  # required fields only
        if missing:
            raise CannotRerun(f"this snapshot did not store the inputs needed to re-run it ({', '.join(sorted(missing))})")
        base_then = kind(**stored)
        value_of = _ri if is_ri else _dcf
        groups = attr.RI_GROUPS if is_ri else attr.DCF_GROUPS
        a = attr.attribute(value_of, base_then, cur.base, s.assumptions, cur.defaults, groups)  # type: ignore[arg-type]

        defaults_now = value_of(cur.base, cur.defaults)  # type: ignore[arg-type]
        if not all(math.isfinite(v) for v in (a.value_then, a.value_now, defaults_now, *(x.value_after for x in a.steps))):
            raise CannotRerun("this thesis gives no finite value on today's data (e.g. equity is no longer positive)")
        steps = list(a.steps)
        if abs(a.value_then - s.value_per_share) > 1e-9:  # engine changed: same inputs now value differently
            steps.insert(0, attr.Step("model", "Mosa model updates (same inputs)", s.value_per_share, a.value_then))
        notes = []
        if _normalizer(s.data_version) != _normalizer(cur.data_version):
            notes.append(f"Mosa's data pipeline changed since this snapshot ({_normalizer(s.data_version)} -> "
                         f"{_normalizer(cur.data_version)}), so part of the data change may come from how filings are read.")
        if a.skipped:
            notes.append("Today's market inputs conflict with this thesis (e.g. terminal growth above today's risk-free "
                         "rate), so they were not applied: " + ", ".join(a.skipped) + ".")
        split = attr.mos_split(s.price, s.value_per_share, cur.price, a.value_now)
        return Rerun(snapshot=s, value_now=a.value_now, price_now=cur.price, price_as_of=cur.price_as_of,
                     data_version_now=cur.data_version, steps=steps, skipped=a.skipped,
                     mos_then=attr.mos(s.price, s.value_per_share), mos_now=attr.mos(cur.price, a.value_now),
                     mos_value_effect=split[0] if split else None, mos_price_effect=split[1] if split else None,
                     defaults_value_now=defaults_now, notes=notes)
