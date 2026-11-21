"""Market-data repository (ADR 019): the only path from services to the data layer's fetchers and caches
(SEC EDGAR fundamentals, Yahoo prices, FRED/Damodaran macro, beta). Services depend on the MarketData protocol,
so tests inject a fake instead of monkeypatching module globals."""
from typing import Protocol

from app.data import beta as beta_mod
from app.data import edgar, peers, prices, service
from app.data import macro as macro_mod
from app.data import rates as rates_mod
from app.data.events import Event, get_events
from app.data.models import Fundamentals, Macro, PriceHistory, Rates


class MarketData(Protocol):
    def fundamentals(self, ticker: str) -> Fundamentals: ...
    def prices(self, ticker: str) -> PriceHistory: ...
    def macro(self) -> Macro: ...
    def rates(self) -> Rates: ...
    def events(self, ticker: str) -> list[Event]: ...
    def beta(self, ticker: str) -> float | None: ...
    def company_name(self, ticker: str) -> str: ...
    def tickers(self) -> list[dict[str, str]]: ...
    def peer_candidates(self, ticker: str) -> list[str]: ...
    def refresh(self, ticker: str) -> None: ...


class LiveMarketData:
    """Default implementation over app.data (each call is cached there; raises app.data.errors.DataError subclasses)."""

    def fundamentals(self, ticker: str) -> Fundamentals:
        return service.get_fundamentals(ticker)

    def refresh(self, ticker: str) -> None:
        """Bypass the 24 h fundamentals and 1 h price caches. Fundamentals re-download only if a new 10-K/10-Q exists."""
        service.get_fundamentals(ticker, refresh=True)
        prices.get_prices(ticker, refresh=True)

    def prices(self, ticker: str) -> PriceHistory:
        return prices.get_prices(ticker)

    def macro(self) -> Macro:
        return macro_mod.get_macro()

    def rates(self) -> Rates:
        """Treasury curve, breakeven inflation, Baa spread; never raises (missing series are None)."""
        return rates_mod.get_rates()

    def events(self, ticker: str) -> list[Event]:
        """8-K red/amber items and restated values over the last three years (#102); raises DataError like fundamentals()."""
        return get_events(ticker)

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
