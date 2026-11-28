"""Signal-quality controller: HTTP shape only; the statistics live in app.backtest.ic, loading in IcBacktestService."""
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import ContainerDep
from app.api.portfolio_backtest import Scope, _tickers
from app.backtest.ic import HORIZONS
from app.services.ic_backtest import IcBacktest, IcBacktestService

router = APIRouter(prefix="/api", tags=["ic-backtest"])

METHOD = ("Does the gap between Mosa's blended value and the price (ln value/close at each quarter-end) predict the price move "
          "that follows? For each quarter-end, stocks are ranked by the gap and by the forward return of the adjusted close "
          "(3, 6, 12 and 36 months) and the rank correlation (IC) is taken across stocks; the ICs are then tested across dates "
          "(never pooled). Dates need at least 8 stocks. Forward windows overlap, so t-stats use Newey-West with h/3 - 1 quarterly lags; "
          "the non-overlapping line uses every (h/3)-th date. Sector-neutral demeans the gap and the return within sector first. "
          "Quintiles (terciles under 30 stocks) show the average return by gap bucket. The error-correction slope regresses each "
          "stock's forward return on its own gap (positive: price moved toward value); half-life only when the slope is between 0 and 1. "
          "Survivorship bias: the list is today's companies. Sectors are today's, not point-in-time; any industry benchmark inside "
          "the value (betas, multiples) is today's too. In-sample, no costs.")


def service(c: ContainerDep) -> IcBacktestService:
    return c.ic


Svc = Annotated[IcBacktestService, Depends(service)]


class SummaryOut(BaseModel):
    n: int
    mean: float | None
    t_nw: float | None
    t_naive: float | None
    hit: float | None
    ir: float | None


class IcPointOut(BaseModel):
    date: date
    ic: float
    ic_sector_neutral: float | None
    names: int


class QuantilesOut(BaseModel):
    buckets: int
    means: list[float]
    spread: SummaryOut  # top minus bottom bucket, per date
    monotonicity: float | None


class HorizonOut(BaseModel):
    months: int
    raw: SummaryOut
    non_overlap: SummaryOut
    sector_neutral: SummaryOut
    series: list[IcPointOut]
    quantiles: QuantilesOut | None
    ec_stocks: int
    ec_share_positive: float | None
    ec_median_beta: float | None
    ec_median_half_life_months: float | None


class CellOut(BaseModel):
    months: int
    mean_ic: float | None
    n_dates: int


class SectorOut(BaseModel):
    sector: str
    tickers: int
    cells: list[CellOut]


class SlopeOut(BaseModel):
    months: int
    n: int
    beta: float | None
    half_life_months: float | None


class StockOut(BaseModel):
    ticker: str
    sector: str
    points: int
    slopes: list[SlopeOut]


class IcBacktestOut(BaseModel):
    used: list[str]
    skipped: dict[str, str]
    pending: list[str]
    dates: int
    first: date | None
    last: date | None
    horizons: list[HorizonOut]
    sectors: list[SectorOut]
    stocks: list[StockOut]
    method: str = METHOD


def _out(r: IcBacktest) -> IcBacktestOut:
    hs = [HorizonOut(
        months=h.months, raw=SummaryOut(**h.raw.__dict__), non_overlap=SummaryOut(**h.non_overlap.__dict__), sector_neutral=SummaryOut(**h.sector_neutral.__dict__),
        series=[IcPointOut(date=d, ic=c, ic_sector_neutral=s, names=n) for d, c, s, n in h.series],
        quantiles=QuantilesOut(buckets=h.quantiles.buckets, means=h.quantiles.means, spread=SummaryOut(**h.quantiles.spread.__dict__), monotonicity=h.quantiles.monotonicity) if h.quantiles else None,
        ec_stocks=h.ec_n, ec_share_positive=h.ec_share_positive, ec_median_beta=h.ec_median_beta, ec_median_half_life_months=h.ec_median_half_life) for h in r.horizons]
    return IcBacktestOut(
        used=r.used, skipped=r.skipped, pending=r.pending, dates=r.dates, first=r.first, last=r.last, horizons=hs,
        sectors=[SectorOut(sector=s.sector, tickers=s.tickers, cells=[CellOut(**c.__dict__) for c in s.cells]) for s in r.sectors],
        stocks=[StockOut(ticker=s.ticker, sector=s.sector, points=s.points,
                         slopes=[SlopeOut(months=m, n=e.n, beta=e.beta, half_life_months=e.half_life_months) for m, e in zip(HORIZONS, s.slopes)]) for s in r.stocks])


@router.get("/ic-backtest", response_model=IcBacktestOut)
def ic_backtest(svc: Svc, tickers: str | None = None, scope: Scope = "all") -> IcBacktestOut:
    """How well the value gap predicted the price move that followed. No tickers means the market list; companies still being
    prepared come back as `pending` (poll until none) and the numbers use only the ones that are ready."""
    return _out(svc.get(_tickers(tickers), scope))
