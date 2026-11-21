"""Financial statements controller (ADR 019): HTTP shapes and wiring only; selection and labelling live in FinancialsService."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel

from app.api.errors import from_data_error
from app.data import service as data_service
from app.data.errors import DataError
from app.data.models import Fundamentals
from app.services.financials import LINES, Column, FinancialsService

router = APIRouter(prefix="/api", tags=["financials"])
Ticker = Annotated[str, Path(pattern=r"^[A-Za-z][A-Za-z0-9.\-]{0,9}$")]


class LineOut(BaseModel):
    key: str
    label: str
    statement: str  # income | balance | cashflow


class ColumnOut(BaseModel):
    label: str
    kind: str  # FY | Q | TTM
    end: date
    fiscal_year: int
    fiscal_quarter: int | None
    filed: date
    derived: bool
    values: dict[str, float | None]

    @classmethod
    def of(cls, c: Column) -> "ColumnOut":
        return cls(label=c.label, kind=c.kind, end=c.end, fiscal_year=c.fiscal_year, fiscal_quarter=c.fiscal_quarter,
                   filed=c.filed, derived=c.derived, values=c.values)


class NoteOut(BaseModel):
    line: str
    severity: str
    message: str
    period_end: date | None


class FinancialsOut(BaseModel):
    ticker: str
    name: str
    currency: str
    unit: str = "USD"  # whole dollars; diluted_shares is a share count
    lines: list[LineOut]
    annual: list[ColumnOut]
    quarterly: list[ColumnOut]
    ttm: ColumnOut | None
    notes: list[NoteOut]


def _load(ticker: str) -> Fundamentals:
    try:
        return data_service.get_fundamentals(ticker.upper())
    except DataError as e:
        raise from_data_error(e) from e


def financials_service() -> FinancialsService:
    return FinancialsService(_load)


Service = Annotated[FinancialsService, Depends(financials_service)]


@router.get("/companies/{ticker}/financials", response_model=FinancialsOut)
def financials(ticker: Ticker, svc: Service) -> FinancialsOut:
    s = svc.statements(ticker)
    return FinancialsOut(ticker=s.ticker, name=s.name, currency=s.currency,
                         lines=[LineOut(key=k, label=lb, statement=st) for k, lb, st in LINES],
                         annual=[ColumnOut.of(c) for c in s.annual], quarterly=[ColumnOut.of(c) for c in s.quarterly],
                         ttm=ColumnOut.of(s.ttm) if s.ttm else None,
                         notes=[NoteOut(line=n.line, severity=n.severity, message=n.message, period_end=n.period_end) for n in s.notes])
