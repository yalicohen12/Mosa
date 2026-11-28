"""Composition root (ADR 019): builds repositories and the stateful services once per process.

Controllers get services through FastAPI dependencies (app/api/deps.py) that read the container; tests swap the
whole container with `app.dependency_overrides[get_container]` and a container built over fake repositories."""
from dataclasses import dataclass

from app import config
from app.repositories.history import HistoryData, LiveHistoryData
from app.repositories.market_data import LiveMarketData, MarketData
from app.repositories.peers import PeerOverrideRepository
from app.services.company_context import CompanyContextService
from app.services.ic_backtest import IcBacktestService
from app.services.market_rates import MarketRatesService
from app.services.peers import PeerService
from app.services.portfolio_backtest import PortfolioBacktestService
from app.services.provenance import ProvenanceService
from app.services.relative import RelativeService
from app.services.tickers import TickerService
from app.services.valuation import ValuationService
from app.services.value_backtest import ValueBacktestService
from app.services.value_history import ValueHistoryService


@dataclass
class Container:
    market: MarketData
    companies: CompanyContextService
    valuation: ValuationService
    tickers: TickerService
    peers: PeerService
    relative: RelativeService
    rates: MarketRatesService
    history: ValueHistoryService
    provenance: ProvenanceService
    backtest: ValueBacktestService
    portfolio: PortfolioBacktestService
    ic: IcBacktestService


def build_container(market: MarketData | None = None, overrides: PeerOverrideRepository | None = None, history: HistoryData | None = None) -> Container:
    m = market or LiveMarketData()
    companies = CompanyContextService(m)
    peers = PeerService(m, overrides or PeerOverrideRepository())
    vh = ValueHistoryService(history or LiveHistoryData(m), store_dir=config.DATA_DIR / "value_history" if history is None else None)
    pf = PortfolioBacktestService(vh, m, background=history is None)
    return Container(market=m, companies=companies, valuation=ValuationService(companies), tickers=TickerService(m),
                     peers=peers, relative=RelativeService(m, companies, peers), rates=MarketRatesService(m),
                     history=vh, provenance=ProvenanceService(companies), backtest=ValueBacktestService(vh, m),
                     portfolio=pf, ic=IcBacktestService(pf))


_default: Container | None = None


def get_container() -> Container:
    global _default
    if _default is None:
        _default = build_container()
    return _default
