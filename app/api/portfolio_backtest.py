"""Portfolio backtest controller: HTTP shape only; the simulation lives in PortfolioBacktestService."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.deps import ContainerDep
from app.backtest.portfolio import Policy, Result
from app.services.portfolio_backtest import HORIZONS, HorizonResult, PortfolioBacktestService

router = APIRouter(prefix="/api", tags=["portfolio-backtest"])

METHOD = ("Historical and in-sample. Equal-weight slots; buys a stock when its price is below Mosa's blended value by the buy "
          "threshold and sells above it by the sell threshold, checked daily against the value as of the latest quarter-end. "
          "Only companies whose value Mosa rates reliable, so it ignores failed companies and anything the model cannot value "
          "(survivorship bias: the list is today's companies). No costs or taxes. The optimiser's held-out result is the "
          "number to trust, not the best in-sample cell.")
MAX_POINTS = 260

Level = Annotated[float, Query(ge=0, le=1)]


class TradeOut(BaseModel):
    ticker: str
    buy_date: date
    buy_price: float
    sell_date: date | None
    sell_price: float | None
    open: bool


class StatsOut(BaseModel):
    total_return: float
    annualised: float
    max_drawdown: float
    pct_invested: float
    avg_positions: float
    equity: list[tuple[date, float]]
    trades: list[TradeOut]


class HorizonOut(BaseModel):
    years: int
    start: date
    portfolio: StatsOut
    benchmark: StatsOut


class PortfolioBacktestOut(BaseModel):
    used: list[str]
    skipped: dict[str, str]
    pending: list[str]
    horizons: list[HorizonOut]
    method: str = METHOD


class CellOut(BaseModel):
    buy_below: float
    sell_above: float
    total_return: float
    annualised: float
    max_drawdown: float
    trades: int


class OptimisedOut(BaseModel):
    years: int
    cells: list[CellOut]
    benchmark_return: float
    best: CellOut
    split: date
    train_best: CellOut
    test: HorizonOut


def _thin(eq: list[tuple[date, float]]) -> list[tuple[date, float]]:
    step = max(-(-len(eq) // MAX_POINTS), 1)
    return eq[::step] + ([eq[-1]] if eq and (len(eq) - 1) % step else [])


def _stats(r: Result, trades: bool = True) -> StatsOut:
    return StatsOut(total_return=r.total_return, annualised=r.annualised, max_drawdown=r.max_drawdown, pct_invested=r.pct_invested,
                    avg_positions=r.avg_positions, equity=_thin(r.equity), trades=[TradeOut(**t.__dict__) for t in r.trades] if trades else [])


def _horizon(h: HorizonResult) -> HorizonOut:
    return HorizonOut(years=h.years, start=h.start, portfolio=_stats(h.portfolio), benchmark=_stats(h.benchmark, trades=False))


def _cell(c) -> CellOut:
    r = c.result
    return CellOut(buy_below=c.buy_below, sell_above=c.sell_above, total_return=r.total_return, annualised=r.annualised,
                   max_drawdown=r.max_drawdown, trades=len(r.trades))


def service(c: ContainerDep) -> PortfolioBacktestService:
    return c.portfolio


Svc = Annotated[PortfolioBacktestService, Depends(service)]


def _tickers(tickers: str | None) -> list[str] | None:
    return [t.strip().upper() for t in tickers.split(",") if t.strip()][:25] if tickers else None


def _policy(slots: int, buy_below: float, sell_above: float, w_conviction: float, sector_cap: int | None) -> Policy:
    return Policy(slots=slots, buy_below=buy_below, sell_above=sell_above, w_conviction=w_conviction, sector_cap=sector_cap)


@router.get("/portfolio-backtest", response_model=PortfolioBacktestOut)
def portfolio_backtest(svc: Svc, tickers: str | None = None, slots: Annotated[int, Query(ge=1, le=50)] = 10,
                       buy_below: Level = 0.2, sell_above: Level = 0.2, w_conviction: Annotated[float, Query(ge=0, le=5)] = 0.0,
                       sector_cap: Annotated[int | None, Query(ge=1, le=50)] = None) -> PortfolioBacktestOut:
    """No tickers means the market (the reliable-ticker universe). Tickers still being prepared come back as `pending`."""
    r = svc.get(_tickers(tickers), _policy(slots, buy_below, sell_above, w_conviction, sector_cap))
    return PortfolioBacktestOut(used=r.used, skipped=r.skipped, pending=r.pending, horizons=[_horizon(h) for h in r.horizons])


@router.get("/portfolio-backtest/optimise", response_model=OptimisedOut | None)
def optimise(svc: Svc, years: Annotated[int, Query()] = 5, tickers: str | None = None, slots: Annotated[int, Query(ge=1, le=50)] = 10,
             w_conviction: Annotated[float, Query(ge=0, le=5)] = 0.0,
             sector_cap: Annotated[int | None, Query(ge=1, le=50)] = None) -> OptimisedOut | None:
    """Grid of thresholds over the window; the first 60% picks the best pair, the last 40% is the honest test."""
    o = svc.optimise(_tickers(tickers), _policy(slots, 0.2, 0.2, w_conviction, sector_cap), years if years in HORIZONS else 5)
    if o is None:
        return None
    return OptimisedOut(years=o.years, cells=[_cell(c) for c in o.cells], benchmark_return=o.benchmark.total_return, best=_cell(o.best),
                        split=o.split, train_best=_cell(o.train_best), test=_horizon(o.test))
