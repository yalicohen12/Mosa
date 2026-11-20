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
from app.engine.schemas import Assumptions
from app.repositories.snapshots import SnapshotAssumptions, SnapshotRecord, SnapshotRepository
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
        last = (p.get("history") or [{}])[-1].get("label", "")
        digest = {k: v for k, v in asdict(c.base).items() if v is None or isinstance(v, (str, int, float, bool))}
        return Valued(value_per_share=float(res.value_per_share), price=p.get("price"), price_as_of=p.get("as_of"),
                      data_version=f"n{config.NORMALIZER_VERSION}:{last}:{p.get('as_of')}", inputs_digest=digest)


def snapshot_service() -> SnapshotService:
    return SnapshotService(SnapshotRepository(), CompanyContextValuator(), config.ENGINE_VERSION)


Service = Annotated[SnapshotService, Depends(snapshot_service)]


@router.post("/companies/{ticker}/snapshots", response_model=SnapshotOut, status_code=201)
def create_snapshot(ticker: Ticker, req: SnapshotCreate, svc: Service) -> SnapshotOut:
    return SnapshotOut.of(svc.create(ticker, req.assumptions, req.label, req.note))


@router.get("/companies/{ticker}/snapshots", response_model=list[SnapshotOut])
def list_snapshots(ticker: Ticker, svc: Service, limit: int = Query(50, ge=1, le=200)) -> list[SnapshotOut]:
    return [SnapshotOut.of(r) for r in svc.list(ticker, limit)]
