"""Composition root (ADR 019): builds repositories and the stateful services once per process.

Controllers get services through FastAPI dependencies (app/api/deps.py) that read the container; tests swap the
whole container with `app.dependency_overrides[get_container]` and a container built over fake repositories."""
from dataclasses import dataclass

from app.repositories.market_data import LiveMarketData, MarketData
from app.services.company_context import CompanyContextService
from app.services.tickers import TickerService
from app.services.valuation import ValuationService


@dataclass
class Container:
    market: MarketData
    companies: CompanyContextService
    valuation: ValuationService
    tickers: TickerService


def build_container(market: MarketData | None = None) -> Container:
    m = market or LiveMarketData()
    companies = CompanyContextService(m)
    return Container(market=m, companies=companies, valuation=ValuationService(companies), tickers=TickerService(m))


_default: Container | None = None


def get_container() -> Container:
    global _default
    if _default is None:
        _default = build_container()
    return _default
