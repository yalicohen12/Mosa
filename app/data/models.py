"""Canonical data models. USD whole dollars, shares in units, rates as decimals, missing = None (never 0).

The per-company fundamentals the engine consumes live in app.engine.fundamentals (Apache-2.0, ADR 014) and are
re-exported here, so the data layer and its callers keep importing them from app.data.models."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel

from app.engine.fundamentals import (BalanceSheet, CashFlow, Financials, FinPeriod, Flag, Fundamentals, IncomeStmt,  # noqa: F401
                                     Period, PeriodData, Quality)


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
