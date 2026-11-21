"""Value history controller (ADR 029): HTTP shape only; the point-in-time evaluation lives in ValueHistoryService."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import ContainerDep
from app.api.params import Ticker
from app.services.value_history import ValueHistoryService

router = APIRouter(prefix="/api", tags=["value-history"])

METHOD = ("Each point re-runs Mosa's default assumptions at that quarter-end using only SEC filings filed, prices, beta and "
          "interest rates known then. It is not a record of what Mosa published; industry benchmarks are not point-in-time.")


class ValuePointOut(BaseModel):
    date: date
    price: float
    bear: float
    base: float
    bull: float
    blended: float


class ValueHistoryOut(BaseModel):
    ticker: str
    points: list[ValuePointOut]
    reason: str | None  # set when there are no points
    method: str = METHOD


def value_history_service(c: ContainerDep) -> ValueHistoryService:
    return c.history


@router.get("/companies/{ticker}/value-history", response_model=ValueHistoryOut)
def value_history(ticker: Ticker, svc: Annotated[ValueHistoryService, Depends(value_history_service)]) -> ValueHistoryOut:
    """Data errors (unknown ticker, SEC outage) propagate to the global handler: 404 / 503."""
    h = svc.get(ticker)
    return ValueHistoryOut(ticker=h.ticker, reason=h.reason,
                           points=[ValuePointOut(date=p.asof, price=p.price, bear=p.bear, base=p.base, bull=p.bull, blended=p.blended) for p in h.points])
