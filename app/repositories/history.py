"""Historical inputs for the point-in-time value history (ADR 029): raw SEC facts, daily prices, rates.

A repository like market_data.py, so the service takes a fake in tests. The loaders are the backtest job's
(daily bars since 2008, FRED DGS10 history, Damodaran ERP history); stale cache files are refreshed here because the
API process outlives the CSVs.
"""
from datetime import timedelta
from typing import Protocol

from app.backtest.pit import PriceSeries
from app.backtest.runner import CompanyData
from app.backtest.runner import MarketData as PitMarket
from app.data import edgar
from app.data.macro import load_damodaran
from app.data.errors import DataError
from app.repositories.market_data import MarketData

PRICE_MAX_AGE_DAYS = 3
RATE_MAX_AGE_DAYS = 7


class HistoryData(Protocol):
    def load(self, ticker: str) -> tuple[CompanyData, PitMarket]:
        """Everything `backtest.runner.evaluate` needs for one company; raises app.data.errors.DataError when it cannot be had."""
        ...

    def prices(self, ticker: str) -> PriceSeries:
        """The daily bars since 2008 that the values are computed from; raises app.data.errors.DataError when there are none."""
        ...


class LiveHistoryData:
    # ponytail: the loaders still live in app.jobs.backtest; move them to app.data when a third caller needs them
    def __init__(self, market: MarketData):
        self._market = market

    def prices(self, ticker: str) -> PriceSeries:
        from app.jobs import backtest as bt

        if (px := bt.load_prices(ticker, PRICE_MAX_AGE_DAYS)) is None:
            raise DataError(f"no price history for {ticker}")
        return px

    def load(self, ticker: str) -> tuple[CompanyData, PitMarket]:
        from app.jobs import backtest as bt  # imported lazily: pulls yfinance and the universe tables

        f = self._market.fundamentals(ticker)
        facts = edgar.fetch_companyfacts(f.cik, ttl=timedelta(days=1))
        px, index = self.prices(ticker), bt.load_prices("SPY", PRICE_MAX_AGE_DAYS)
        if index is None:
            raise DataError(f"no price history for {ticker}")
        return (CompanyData(ticker=ticker, cik=f.cik, sic=f.sic, facts=facts, prices=px),
                PitMarket(index=index, rf=bt.load_rf(RATE_MAX_AGE_DAYS), erp=bt.load_erp(), industry=load_damodaran()[2]))
