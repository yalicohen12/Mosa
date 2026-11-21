"""Decision journal controller (#116, ADR 019): HTTP shapes and wiring only; rules live in JournalService, SQL in
JournalRepository. Unknown tickers and price outages propagate to the global data-error handler (404 / 503)."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field

from app.api.deps import ContainerDep
from app.api.errors import ApiError
from app.engine.calibration import CalibrationReport
from app.repositories.journal import JournalRecord, JournalRepository
from app.services.journal import EntryNotFound, InvalidEntry, JournalService

router = APIRouter(prefix="/api/journal", tags=["journal"])


class JournalEntryIn(BaseModel):
    ticker: str = Field(min_length=1, max_length=10, pattern=r"^[A-Za-z0-9.\-]+$")
    thesis: str = Field(min_length=1, max_length=500)
    probability: float = Field(ge=0.0, le=1.0)
    review_date: date
    value: float | None = Field(default=None, gt=0)
    mc_p10: float | None = Field(default=None, gt=0)
    mc_p90: float | None = Field(default=None, gt=0)


class OutcomeIn(BaseModel):
    outcome: bool | None  # null re-opens the entry


class JournalEntryOut(BaseModel):
    id: str
    ticker: str
    thesis: str
    probability: float
    review_date: str
    price_at_entry: float | None
    value_at_entry: float | None
    mc_p10: float | None
    mc_p90: float | None
    outcome: bool | None
    resolved_at: str | None
    price_at_review: float | None
    band_hit: bool | None
    created_at: str

    @classmethod
    def of(cls, e: JournalRecord) -> "JournalEntryOut":
        return cls(**e.model_dump(exclude={"user_id"}))


def journal_service(c: ContainerDep) -> JournalService:
    return JournalService(JournalRepository(), c.market.prices)


Service = Annotated[JournalService, Depends(journal_service)]


def _missing(entry_id: str) -> ApiError:
    return ApiError(404, "entry_not_found", f"no journal entry {entry_id}")


@router.get("", response_model=list[JournalEntryOut])
def list_journal(svc: Service, ticker: str | None = None) -> list[JournalEntryOut]:
    """Your theses, newest first; entries past their review date get the P10-P90 band check filled in."""
    return [JournalEntryOut.of(e) for e in svc.list(ticker)]


@router.post("", response_model=JournalEntryOut, status_code=201, responses={422: {}})
def create_journal_entry(body: JournalEntryIn, svc: Service) -> JournalEntryOut:
    try:
        return JournalEntryOut.of(svc.create(body.ticker, body.thesis, body.probability, body.review_date, body.value,
                                             body.mc_p10, body.mc_p90))
    except InvalidEntry as e:
        raise ApiError(422, "invalid_entry", str(e)) from e


@router.put("/{entry_id}/outcome", response_model=JournalEntryOut, responses={404: {}})
def resolve_journal_entry(entry_id: str, body: OutcomeIn, svc: Service) -> JournalEntryOut:
    """Mark whether the thesis held (true / false), or re-open it (null)."""
    try:
        return JournalEntryOut.of(svc.resolve(entry_id, body.outcome))
    except EntryNotFound as e:
        raise _missing(entry_id) from e


@router.delete("/{entry_id}", status_code=204, responses={404: {}})
def delete_journal_entry(entry_id: str, svc: Service) -> Response:
    try:
        svc.delete(entry_id)
    except EntryNotFound as e:
        raise _missing(entry_id) from e
    return Response(status_code=204)


@router.get("/calibration", response_model=CalibrationReport)
def journal_calibration(svc: Service) -> CalibrationReport:
    """Brier score and calibration curve of your resolved theses, and how often the price landed in your P10-P90 bands.
    Hidden (ready = false) until 5 theses are resolved."""
    return svc.report()
