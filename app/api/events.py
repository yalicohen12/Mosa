"""Filing events controller (#102, ADR 019): HTTP shapes only; parsing lives in app.data.events via EventsService."""
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import ContainerDep
from app.services.events import EventsService

router = APIRouter(prefix="/api", tags=["events"])
from app.api.params import Ticker  # noqa: E402


class EventOut(BaseModel):
    filed: str       # ISO date
    kind: str        # "8-K" | "restatement"
    severity: str    # "red" | "amber"
    code: str        # 8-K item ("4.02") or the restated XBRL concept
    title: str
    accn: str
    url: str         # EDGAR filing
    change: float | None  # restatements: relative change vs the first reported value


def events_service(c: ContainerDep) -> EventsService:
    return EventsService(c.market)


@router.get("/companies/{ticker}/events", response_model=list[EventOut])
def company_events(ticker: Ticker, svc: Annotated[EventsService, Depends(events_service)]) -> list[EventOut]:
    """8-K red-flag (4.02, 4.01, 3.01, 2.06, 2.04, 1.03, 1.05) and amber items plus restated values, last three years."""
    return [EventOut(**vars(e)) for e in svc.list(ticker)]
