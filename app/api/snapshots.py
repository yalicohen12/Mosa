"""Snapshot controller (ADR 019): HTTP shapes and wiring only; rules live in SnapshotService, SQL in SnapshotRepository."""
import math
from dataclasses import asdict
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field

from app import config
from app.api import routes
from app.api.errors import ApiError
from app.engine import residual_income as ri_eng
from app.engine.dcf import value
from app.engine.residual_income import RIAssumptions
from app.engine.schemas import Assumptions
from app.repositories.snapshots import SnapshotAssumptions, SnapshotRecord, SnapshotRepository
from app.services.rerun import CannotRerun, Current, RerunService, SnapshotNotFound
from app.services.snapshots import SnapshotService, Valued

router = APIRouter(prefix="/api", tags=["snapshots"])
Ticker = Annotated[str, Path(pattern=r"^[A-Za-z][A-Za-z0-9.\-]{0,9}$")]


class SnapshotCreate(BaseModel):
    assumptions: SnapshotAssumptions
    label: str | None = Field(default=None, max_length=80)
    note: str | None = Field(default=None, max_length=2000)


class SnapshotOut(BaseModel):
    id: str
    ticker: str
    kind: str
    label: str | None
    note: str | None
    assumptions: SnapshotAssumptions
    data_version: str
    engine_version: str
    price: float | None
    price_as_of: str | None
    value_per_share: float
    created_at: str

    @classmethod
    def of(cls, r: SnapshotRecord) -> "SnapshotOut":
        return cls(**r.model_dump(include=set(cls.model_fields)))


class CompanyContextValuator:
    """Adapter from the existing company context (routes._ready, in-process cache) to the service's Valuator protocol.
    Moves into a CompanyContextService when the remaining routes are layered (#40)."""

    def value(self, ticker: str, assumptions: SnapshotAssumptions) -> Valued:
        c = routes._ready(ticker)
        p = c.payload
        if p.get("model") == "ri":
            res = ri_eng.ri_value(c.base, routes._ri(assumptions), reverse=False)
        elif isinstance(assumptions, Assumptions):
            res = value(c.base, assumptions, reverse=False)
        else:
            raise ApiError(422, "invalid_assumptions", "DCF company: send DCF assumptions")
        if not math.isfinite(res.value_per_share):
            raise ApiError(422, "not_meaningful", "these assumptions give no finite value per share; nothing saved")
        digest = {k: v for k, v in asdict(c.base).items() if v is None or isinstance(v, (str, int, float, bool))}
        return Valued(value_per_share=float(res.value_per_share), price=p.get("price"), price_as_of=p.get("as_of"),
                      data_version=_data_version(p), inputs_digest=digest)

    def current(self, ticker: str) -> Current:
        c = routes._ready(ticker)
        p = c.payload
        ri = p.get("model") == "ri"
        d = p["default_assumptions"]["base"]
        defaults = RIAssumptions.model_validate(d) if ri else Assumptions.model_validate(d)
        return Current(model="ri" if ri else "dcf", base=c.base, defaults=defaults, price=p.get("price"),
                       price_as_of=p.get("as_of"), data_version=_data_version(p))


def _data_version(p: dict) -> str:
    last = (p.get("history") or [{}])[-1].get("label", "")
    return f"n{config.NORMALIZER_VERSION}:{last}:{p.get('as_of')}"


def snapshot_service() -> SnapshotService:
    return SnapshotService(SnapshotRepository(), CompanyContextValuator(), config.ENGINE_VERSION)


def rerun_service() -> RerunService:
    return RerunService(SnapshotRepository(), CompanyContextValuator())


Service = Annotated[SnapshotService, Depends(snapshot_service)]


@router.post("/companies/{ticker}/snapshots", response_model=SnapshotOut, status_code=201)
def create_snapshot(ticker: Ticker, req: SnapshotCreate, svc: Service) -> SnapshotOut:
    return SnapshotOut.of(svc.create(ticker, req.assumptions, req.label, req.note))


@router.get("/companies/{ticker}/snapshots", response_model=list[SnapshotOut])
def list_snapshots(ticker: Ticker, svc: Service, limit: int = Query(50, ge=1, le=200)) -> list[SnapshotOut]:
    return [SnapshotOut.of(r) for r in svc.list(ticker, limit)]


class StepOut(BaseModel):
    group: str
    label: str
    value_before: float
    value_after: float
    delta: float


class RerunPoint(BaseModel):
    value_per_share: float
    price: float | None
    price_as_of: str | None
    data_version: str
    margin_of_safety: float | None


class RerunOut(BaseModel):
    snapshot_id: str
    ticker: str
    created_at: str
    then: RerunPoint
    now: RerunPoint
    steps: list[StepOut]                  # sum(delta) == now.value_per_share - then.value_per_share
    mos_value_effect: float | None        # MoS change from the value moving (price held at then)
    mos_price_effect: float | None        # MoS change from the price moving (value held at now)
    defaults_value_now: float             # today's default (Base) assumptions on today's data, for comparison
    notes: list[str]


RerunSvc = Annotated[RerunService, Depends(rerun_service)]
SnapshotId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


@router.post("/snapshots/{snapshot_id}/rerun", response_model=RerunOut, responses={404: {}, 422: {}})
def rerun_snapshot(snapshot_id: SnapshotId, svc: RerunSvc) -> RerunOut:
    try:
        r = svc.rerun(snapshot_id)
    except SnapshotNotFound as e:
        raise ApiError(404, "not_found", "snapshot not found") from e
    except CannotRerun as e:
        raise ApiError(422, "cannot_rerun", str(e)) from e
    s = r.snapshot
    return RerunOut(
        snapshot_id=s.id, ticker=s.ticker, created_at=s.created_at,
        then=RerunPoint(value_per_share=s.value_per_share, price=s.price, price_as_of=s.price_as_of, data_version=s.data_version,
                        margin_of_safety=r.mos_then),
        now=RerunPoint(value_per_share=r.value_now, price=r.price_now, price_as_of=r.price_as_of, data_version=r.data_version_now,
                       margin_of_safety=r.mos_now),
        steps=[StepOut(group=x.group, label=x.label, value_before=x.value_before, value_after=x.value_after, delta=x.delta) for x in r.steps],
        mos_value_effect=r.mos_value_effect, mos_price_effect=r.mos_price_effect, defaults_value_now=r.defaults_value_now, notes=r.notes)
