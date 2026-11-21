"""Fake repositories for API tests (ADR 019): inject a container instead of monkeypatching module globals."""
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from fastapi import FastAPI

from app.container import Container, build_container, get_container
from app.data.errors import DataError
from app.data.events import Event
from app.data.models import Fundamentals, Macro, PriceHistory, Rates


def _unavailable() -> Macro:
    raise DataError("macro unavailable in tests")


class FakeMarketData:
    """MarketData over callables; by default macro and beta are unavailable (the service falls back to 4.5% / sector beta)."""

    def __init__(self, fundamentals: Callable[[str], Fundamentals], prices: Callable[[str], PriceHistory],
                 macro: Callable[[], Macro] = _unavailable, beta: Callable[[str], float | None] | None = None,
                 names: dict[str, str] | None = None, tickers: list[dict[str, str]] | None = None,
                 candidates: Callable[[str], list[str]] | None = None):
        self._f, self._p, self._m, self._b = fundamentals, prices, macro, beta
        self.names = names or {}
        self.ticker_rows = tickers or []
        self.candidates = candidates or (lambda t: [])
        self.container: Container | None = None  # set by tests that need the services behind the app

    def set_fundamentals(self, fn: Callable[[str], Fundamentals]) -> None:
        self._f = fn

    def fundamentals(self, ticker: str) -> Fundamentals:
        return self._f(ticker)

    def prices(self, ticker: str) -> PriceHistory:
        return self._p(ticker)

    def macro(self) -> Macro:
        return self._m()

    def events(self, ticker: str) -> list[Event]:
        return getattr(self, "events_value", {}).get(ticker.upper(), [])

    def rates(self) -> Rates:
        return getattr(self, "rates_value", Rates())  # no market rates unless a test sets rates_value

    def beta(self, ticker: str) -> float | None:
        if self._b is None:
            raise DataError("beta unavailable in tests")
        return self._b(ticker)

    def company_name(self, ticker: str) -> str:
        if ticker.upper() not in self.names:
            raise DataError("unknown")
        return self.names[ticker.upper()]

    def tickers(self) -> list[dict[str, str]]:
        return self.ticker_rows

    def peer_candidates(self, ticker: str) -> list[str]:
        return self.candidates(ticker)

    def refresh(self, ticker: str) -> None:
        self.refreshed = [*getattr(self, "refreshed", []), ticker.upper()]


@contextmanager
def injected(app: FastAPI, market: FakeMarketData) -> Iterator[Container]:
    """Serve `app` from a fresh container over `market` for the duration of the block."""
    c = build_container(market)
    app.dependency_overrides[get_container] = lambda: c
    try:
        yield c
    finally:
        app.dependency_overrides.pop(get_container, None)
