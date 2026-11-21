"""Financial statements controller (ADR 019): HTTP shapes and wiring only; selection and labelling live in FinancialsService."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import ContainerDep
from app.services.financials import LINES, Column, FinancialsService

router = APIRouter(prefix="/api", tags=["financials"])
from app.api.params import Ticker  # noqa: E402


class LineOut(BaseModel):
    key: str
    label: str
    statement: str  # income | balance | cashflow


class SourceOut(BaseModel):
    """The XBRL fact behind one statement cell (#107)."""
    tag: str
    accn: str
    form: str
    filed: date | None
    derived: bool
    note: str | None
    url: str | None


class ColumnOut(BaseModel):
    label: str
    kind: str  # FY | Q | TTM
    end: date
    fiscal_year: int
    fiscal_quarter: int | None
    filed: date
    derived: bool
    values: dict[str, float | None]
    sources: dict[str, SourceOut] = {}

    @classmethod
    def of(cls, c: Column) -> "ColumnOut":
        return cls(label=c.label, kind=c.kind, end=c.end, fiscal_year=c.fiscal_year, fiscal_quarter=c.fiscal_quarter,
                   filed=c.filed, derived=c.derived, values=c.values,
                   sources={k: SourceOut(**vars(v)) for k, v in c.sources.items()})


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


def financials_service(c: ContainerDep) -> FinancialsService:
    """Data errors (unknown ticker, SEC outage) propagate to the global handler: 404 / 503."""
    return FinancialsService(lambda t: c.market.fundamentals(t.upper()))


Service = Annotated[FinancialsService, Depends(financials_service)]


@router.get("/companies/{ticker}/financials", response_model=FinancialsOut)
def financials(ticker: Ticker, svc: Service) -> FinancialsOut:
    s = svc.statements(ticker)
    return FinancialsOut(ticker=s.ticker, name=s.name, currency=s.currency,
                         lines=[LineOut(key=k, label=lb, statement=st) for k, lb, st in LINES],
                         annual=[ColumnOut.of(c) for c in s.annual], quarterly=[ColumnOut.of(c) for c in s.quarterly],
                         ttm=ColumnOut.of(s.ttm) if s.ttm else None,
                         notes=[NoteOut(line=n.line, severity=n.severity, message=n.message, period_end=n.period_end) for n in s.notes])
