"""Canonical data models. USD whole dollars, shares in units, rates as decimals, missing = None (never 0).

The per-company fundamentals the engine consumes live in app.engine.fundamentals (Apache-2.0, ADR 014) and are
re-exported here, so the data layer and its callers keep importing them from app.data.models."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel

from app.engine.fundamentals import (BalanceSheet, CashFlow, FactSource, Financials, FinPeriod, Flag, Fundamentals,  # noqa: F401
                                     IncomeStmt, Period, PeriodData, Quality)


class Bar(BaseModel):
    date: date
    open: float
    high: float
    low: float
    close: float
    adj_close: float
    volume: float


class PriceHistory(BaseModel):
    ticker: str
    bars: list[Bar]
    splits: list[tuple[date, float]] = []
    dividends: list[tuple[date, float]] = []
    last_price: float
    last_date: date
    sector: str | None = None
    industry: str | None = None
    market_cap: float | None = None
    flags: list[Flag] = []   # e.g. stale_data:yfinance


class IndustryRow(BaseModel):
    name: str
    unlevered_beta: float | None = None
    operating_margin: float | None = None
    ev_ebitda: float | None = None
    pe: float | None = None


class RatePoint(BaseModel):
    value: float          # decimal: 0.0425 = 4.25%
    as_of: date
    source: str           # series and provider, e.g. "FRED DGS30" or "US Treasury par yield 30 Yr"


class Rates(BaseModel):
    """Market rates beyond the 10y risk-free (#109). Every field is optional: a missing series never blocks a valuation."""
    curve: dict[str, RatePoint] = {}            # tenor ("1y", "5y", "10y", "20y", "30y") -> Treasury constant-maturity yield
    breakeven_10y: RatePoint | None = None      # 10y breakeven inflation (FRED T10YIE)
    baa_spread: RatePoint | None = None         # Moody's Baa corporate yield minus 10y Treasury (FRED BAA10Y), cross-check only
    flags: list[Flag] = []


class Macro(BaseModel):
    rf_10y: float
    rf_date: date
    erp: float
    erp_year: int | None = None
    industry: dict[str, IndustryRow] = {}
    flags: list[Flag] = []


class BetaResult(BaseModel):
    raw: float
    adjusted: float
    r2: float
    n_obs: int
    window: tuple[date, date]
    method: str


class MultiplePoint(BaseModel):
    date: date
    price: float
    market_cap: float | None = None
    ev: float | None = None
    pe: float | None = None
    pb: float | None = None
    ps: float | None = None
    ev_sales: float | None = None
    ev_ebitda: float | None = None
    ev_ebit: float | None = None
    ev_fcff: float | None = None
