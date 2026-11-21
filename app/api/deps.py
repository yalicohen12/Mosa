"""FastAPI dependencies that hand controllers their services from the container (ADR 019)."""
from typing import Annotated

from fastapi import Depends

from app.container import Container, get_container
from app.services.company_context import CompanyContextService
from app.services.relative import RelativeService
from app.services.tickers import TickerService
from app.services.valuation import ValuationService

ContainerDep = Annotated[Container, Depends(get_container)]


def company_service(c: ContainerDep) -> CompanyContextService:
    return c.companies


def valuation_service(c: ContainerDep) -> ValuationService:
    return c.valuation


def ticker_service(c: ContainerDep) -> TickerService:
    return c.tickers


def relative_service(c: ContainerDep) -> RelativeService:
    return c.relative


Companies = Annotated[CompanyContextService, Depends(company_service)]
Valuations = Annotated[ValuationService, Depends(valuation_service)]
Tickers = Annotated[TickerService, Depends(ticker_service)]
Relatives = Annotated[RelativeService, Depends(relative_service)]
