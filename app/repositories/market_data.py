"""Market-data repository (ADR 019): the only path from services to the data layer's fetchers and caches
(SEC EDGAR fundamentals, Yahoo prices, FRED/Damodaran macro, beta). Services depend on the MarketData protocol,
so tests inject a fake instead of monkeypatching module globals."""
from typing import Protocol

from app.data import beta as beta_mod
from app.data import edgar, macro as macro_mod, peers, prices, service
from app.data.models import Fundamentals, Macro, PriceHistory


class MarketData(Protocol):
    def fundamentals(self, ticker: str) -> Fundamentals: ...
    def prices(self, ticker: str) -> PriceHistory: ...
    def macro(self) -> Macro: ...
    def beta(self, ticker: str) -> float | None: ...
    def company_name(self, ticker: str) -> str: ...
    def tickers(self) -> list[dict[str, str]]: ...
    def peer_candidates(self, ticker: str) -> list[str]: ...


class LiveMarketData:
    """Default implementation over app.data (each call is cached there; raises app.data.errors.DataError subclasses)."""

    def fundamentals(self, ticker: str) -> Fundamentals:
        return service.get_fundamentals(ticker)

    def prices(self, ticker: str) -> PriceHistory:
        return prices.get_prices(ticker)

    def macro(self) -> Macro:
        return macro_mod.get_macro()

    def beta(self, ticker: str) -> float | None:
        """Blume-adjusted beta; raises InsufficientHistory / DataError when it cannot be computed."""
        return beta_mod.compute_beta(ticker).adjusted

    def company_name(self, ticker: str) -> str:
        return edgar.resolve_ticker(ticker.upper())[1]

    def tickers(self) -> list[dict[str, str]]:
        return edgar.list_tickers()

    def peer_candidates(self, ticker: str) -> list[str]:
        """Same-industry then same-sector tickers from Yahoo (cached 30 days); [] when unavailable."""
        return peers.candidates(ticker)
