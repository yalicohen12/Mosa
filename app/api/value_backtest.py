"""Value backtest controller: HTTP shape only; the walk lives in ValueBacktestService."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.deps import ContainerDep
from app.api.params import Ticker
from app.backtest.valuewalk import Result
from app.services.value_backtest import ValueBacktestService

router = APIRouter(prefix="/api", tags=["value-backtest"])

METHOD = ("Historical and in-sample: buys when the price is below Mosa's blended value by the buy threshold and sells when it is "
          "above by the sell threshold, checked daily against the value as of the latest quarter-end. A single stock gives few "
          "trades, so treat any one cell as an illustration, not an expectation. No costs or taxes.")

Level = Annotated[float, Query(ge=0, le=1)]


class TradeOut(BaseModel):
    buy_date: date
    buy_price: float
    sell_date: date | None
    sell_price: float | None
    open: bool


class ResultOut(BaseModel):
    buy_below: float
    sell_above: float
    total_return: float
    annualised: float
    pct_invested: float
    max_drawdown: float
    trades: list[TradeOut]


class WalkPointOut(BaseModel):
    date: date
    close: float
    value: float


class ValueBacktestOut(BaseModel):
    ticker: str
    reason: str | None
    grid: list[ResultOut]
    benchmark: ResultOut | None
    selected: ResultOut | None
    walk: list[WalkPointOut]
    method: str = METHOD


def value_backtest_service(c: ContainerDep) -> ValueBacktestService:
    return c.backtest


def _out(r: Result | None) -> ResultOut | None:
    return None if r is None else ResultOut(**{**r.__dict__, "trades": [TradeOut(**t.__dict__) for t in r.trades]})


@router.get("/companies/{ticker}/value-backtest", response_model=ValueBacktestOut)
def value_backtest(ticker: Ticker, svc: Annotated[ValueBacktestService, Depends(value_backtest_service)],
                   buy_below: Level = 0.2, sell_above: Level = 0.2) -> ValueBacktestOut:
    """Data errors (unknown ticker, SEC outage) propagate to the global handler: 404 / 503."""
    r = svc.get(ticker, buy_below, sell_above)
    return ValueBacktestOut(ticker=r.ticker, reason=r.reason, grid=[_out(g) for g in r.grid], benchmark=_out(r.benchmark),
                            selected=_out(r.selected), walk=[WalkPointOut(date=d, close=c, value=v) for d, c, v in r.walk])
