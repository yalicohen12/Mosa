"""Portfolio backtest controller: HTTP shape only; the simulation lives in PortfolioBacktestService."""
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.api.deps import ContainerDep
from app.api.params import Ticker
from app.backtest.portfolio import Policy, Result
from app.backtest.pit import DELIST_GAP_DAYS, DELIST_RETURN
from app.backtest.valuewalk import MAX_VALUE_AGE_DAYS
from app.services.portfolio_backtest import DEFAULT_UNIVERSE, HORIZONS, SWEEP_SIZE, HorizonResult, PortfolioBacktestService

router = APIRouter(prefix="/api", tags=["portfolio-backtest"])

METHOD = ("Historical and in-sample. Equal-weight slots; buys a stock when its price is below Mosa's blended value by the buy "
          "threshold and sells above it by the sell threshold, checked daily against the value as of the latest quarter-end. "
          "The company list is chosen with hindsight (survivorship bias), in three steps you can see and switch: (1) only companies that "
          "exist and trade today, so failed, acquired and delisted companies are absent; (2) only companies Mosa rates reliable today; "
          "(3) optionally only those whose latest history value is within 0.5x-2x of today's live value (the 'pit_over_live' filter), "
          "which removes names where the model and the price later diverged. The 'sp500_all' list instead takes every current S&P 500 member with no "
          "reliability filter: a company stays in even if some quarters cannot be valued (only those points are skipped; a value older than "
          f"{MAX_VALUE_AGE_DAYS} days is not used), and names the models do not cover (REITs, insurers, banks and brokers, foreign IFRS filers) are counted "
          "by reason, not hidden. It uses today's membership, so companies that left the index are absent and it is not point-in-time. 'sp500' and 'nasdaq100' scopes use today's index members. "
          f"A stock that stops trading is treated as a {DELIST_RETURN:.0%} terminal loss (assumption, no delisting-return data) once its last bar is "
          f"over {DELIST_GAP_DAYS} days before the newest bar. No costs or taxes unless set. The settings comparison tries {SWEEP_SIZE} settings "
          "on the same data, so its best row is optimistic: splitting the period in two does not make it out-of-sample. "
          "Survivorship bound (crude): names with no current ticker cannot be priced; the 'if the missing names returned R' table blends "
          "(1-f)*result + f*R into the benchmark and the rule (buy-and-hold blend over the horizon, same R for every missing name; the rule "
          "is shown holding them at the benchmark's weight, and at twice it). A sensitivity bound, not a correction. "
          "Point-in-time members (toggle, ignores the list/scope choice): the pool is every name that was ever in the S&P 500 in the window "
          "(Wikipedia-reconstructed intervals, app/backtest/sp500_membership.csv; the 2016-12-31 snapshot members count from the start of the window); "
          "a stock can only be BOUGHT on days it was a member, a held stock that leaves is kept until the usual sell rules; the 'same companies held' "
          "benchmark is rebalanced daily to equal weight over the stocks that were members the day before (joiners enter, leavers drop out without a loss). "
          "Names that cannot be priced, fail the recycled-ticker check (first price bar over 30 days after joining) or cannot be valued are counted by reason "
          "in the universe note, not silently dropped; the remaining bias is stated there.")
MAX_POINTS = 260

Level = Annotated[float, Query(ge=0, le=1)]
Drift = Annotated[float | None, Query(ge=0, le=5)]  # buy only stocks whose value moved less than this over the last year
Cost = Annotated[float, Query(ge=0, le=0.05)]  # per trade, each side
Scope = Literal["all", "sp500", "nasdaq100", "both"]
UniverseQ = Literal["unfiltered", "filtered", "preregistered", "sp500_all"]  # which company list: see PortfolioBacktestService.universe_info


class TradeOut(BaseModel):
    ticker: str
    buy_date: date
    buy_price: float
    sell_date: date | None
    sell_price: float | None
    open: bool
    mark: float | None
    delisted: bool = False  # closed at the assumed terminal loss because the stock stopped trading


class StatsOut(BaseModel):
    total_return: float
    annualised: float
    max_drawdown: float
    pct_invested: float
    avg_positions: float
    equity: list[tuple[date, float]]
    trades: list[TradeOut]
    delisted: int = 0  # trades closed by a delisting (terminal loss) in this run


class HorizonOut(BaseModel):
    years: int
    start: date
    portfolio: StatsOut
    benchmark: StatsOut
    indices: dict[str, StatsOut]  # SPY and QQQ held over the same days


class BoundRowOut(BaseModel):
    years: int
    f: float  # missing share of the names
    scenario: str
    ret: float  # the missing names' return over the horizon
    bench: float  # adjusted total returns
    rule: float
    excess: float
    rule_tilt: float  # rule holds missing names at twice the benchmark's weight
    excess_tilt: float


class PortfolioBacktestOut(BaseModel):
    used: list[str]
    skipped: dict[str, str]
    pending: list[str]
    horizons: list[HorizonOut]
    sectors: dict[str, str]
    scopes: dict[str, int]
    universe: dict = {}  # list in use, its size, and how many names each hindsight filter removed
    delisted: dict[str, date] = {}  # tickers in the run whose last bar is well before the newest bar
    bound: list[BoundRowOut] = []  # survivorship sensitivity: if the missing names returned R
    missing_note: str = ""
    method: str = METHOD


class SweepRowOut(BaseModel):
    slots: int
    w_conviction: float
    buy_below: float
    sell_above: float
    total_return: float
    annualised: float
    max_drawdown: float
    trades: int
    first_return: float
    last_return: float


class SweepOut(BaseModel):
    years: int
    split: date
    benchmark_return: float
    benchmark_first: float
    benchmark_last: float
    rows: list[SweepRowOut]
    settings_tested: int = SWEEP_SIZE
    expected_both_by_chance: float = SWEEP_SIZE / 4  # coin-flip estimate of settings beating holding in both parts with no edge; overlapping settings make the real figure lower, not zero


class PlaceboOut(BaseModel):
    years: int
    rule_return: float
    placebo_median: float
    placebo_p10: float
    placebo_p90: float
    beats: int  # how many placebo runs the rule beat
    runs: int
    p_value: float  # (1 + runs at or above the rule's return) / (runs + 1): how often a shuffled signal does as well
    dip_return: float  # control 2: the same rule with each stock's own price from about 3 months earlier as its value


class WalkPointOut(BaseModel):
    date: date
    close: float
    bear: float
    value: float
    bull: float


class WalkOut(BaseModel):
    ticker: str
    points: list[WalkPointOut]  # price and the Mosa value in force, to draw one trade against


def _thin(eq: list[tuple[date, float]]) -> list[tuple[date, float]]:
    step = max(-(-len(eq) // MAX_POINTS), 1)
    return eq[::step] + ([eq[-1]] if eq and (len(eq) - 1) % step else [])


def _stats(r: Result, trades: bool = True) -> StatsOut:
    return StatsOut(total_return=r.total_return, annualised=r.annualised, max_drawdown=r.max_drawdown, pct_invested=r.pct_invested,
                    avg_positions=r.avg_positions, equity=_thin(r.equity), trades=[TradeOut(**t.__dict__) for t in r.trades] if trades else [],
                    delisted=sum(t.delisted for t in r.trades))


def _horizon(h: HorizonResult) -> HorizonOut:
    return HorizonOut(years=h.years, start=h.start, portfolio=_stats(h.portfolio), benchmark=_stats(h.benchmark, trades=False),
                      indices={k: _stats(v, trades=False) for k, v in h.indices.items()})


def service(c: ContainerDep) -> PortfolioBacktestService:
    return c.portfolio


Svc = Annotated[PortfolioBacktestService, Depends(service)]


def _tickers(tickers: str | None) -> list[str] | None:
    return [t.strip().upper() for t in tickers.split(",") if t.strip()][:25] if tickers else None


def _policy(slots: int, buy_below: float, sell_above: float, w_conviction: float, sector_cap: int | None, invert: bool = False, cost: float = 0.0, max_drift: float | None = None) -> Policy:
    return Policy(slots=slots, buy_below=buy_below, sell_above=sell_above, w_conviction=w_conviction, sector_cap=sector_cap, invert=invert, cost=cost, max_drift=max_drift)


@router.get("/portfolio-backtest", response_model=PortfolioBacktestOut)
def portfolio_backtest(svc: Svc, tickers: str | None = None, slots: Annotated[int, Query(ge=1, le=50)] = 10,
                       buy_below: Level = 0.2, sell_above: Level = 0.2, w_conviction: Annotated[float, Query(ge=0, le=5)] = 0.0,
                       sector_cap: Annotated[int | None, Query(ge=1, le=50)] = None, invert: bool = False, scope: Scope = "all", cost: Cost = 0.0, max_drift: Drift = None,
                       universe: UniverseQ = DEFAULT_UNIVERSE, pit_members: bool = False) -> PortfolioBacktestOut:
    """No tickers means the market (the reliable-ticker universe). Tickers still being prepared come back as `pending`.
    `invert` runs the mirror rule (buy above value, sell below it) as a control. `scope` narrows the market to an index."""
    r = svc.get(_tickers(tickers), _policy(slots, buy_below, sell_above, w_conviction, sector_cap, invert, cost, max_drift), scope, universe, pit_members)
    return PortfolioBacktestOut(used=r.used, skipped=r.skipped, pending=r.pending, horizons=[_horizon(h) for h in r.horizons], sectors=r.sectors, scopes=r.scopes,
                                universe=r.universe, delisted=r.delisted,
                                bound=[BoundRowOut(years=y, f=f, **sc.__dict__) for y, f, scs in r.bound for sc in scs],
                                missing_note=f"{r.missing[0]} of {r.missing[1]}: {r.missing[2]}" if r.missing[1] else "")


@router.get("/portfolio-backtest/sweep", response_model=SweepOut | None)
def sweep(svc: Svc, years: Annotated[int, Query()] = 5, tickers: str | None = None,
          sector_cap: Annotated[int | None, Query(ge=1, le=50)] = None, invert: bool = False, scope: Scope = "all", cost: Cost = 0.0, max_drift: Drift = None,
          universe: UniverseQ = DEFAULT_UNIVERSE, pit_members: bool = False) -> SweepOut | None:
    """Slots x ranking x buy x sell: what each combination would have returned, over the window and in its two parts."""
    o = svc.sweep(_tickers(tickers), _policy(10, 0.2, 0.2, 0.0, sector_cap, invert, cost, max_drift), years if years in HORIZONS else 5, scope, universe, pit_members)
    if o is None:
        return None
    rows = [SweepRowOut(slots=r.slots, w_conviction=r.w_conviction, buy_below=r.buy_below, sell_above=r.sell_above, total_return=r.full.total_return,
                        annualised=r.full.annualised, max_drawdown=r.full.max_drawdown, trades=len(r.full.trades),
                        first_return=r.first.total_return, last_return=r.last.total_return) for r in o.rows]
    return SweepOut(years=o.years, split=o.split, benchmark_return=o.benchmark[0], benchmark_first=o.benchmark[1], benchmark_last=o.benchmark[2], rows=rows)


@router.get("/portfolio-backtest/placebo", response_model=PlaceboOut | None)
def placebo(svc: Svc, years: Annotated[int, Query()] = 5, tickers: str | None = None, slots: Annotated[int, Query(ge=1, le=50)] = 10,
            buy_below: Level = 0.2, sell_above: Level = 0.2, w_conviction: Annotated[float, Query(ge=0, le=5)] = 0.0,
            sector_cap: Annotated[int | None, Query(ge=1, le=50)] = None, invert: bool = False, scope: Scope = "all", cost: Cost = 0.0, max_drift: Drift = None,
            universe: UniverseQ = DEFAULT_UNIVERSE, pit_members: bool = False) -> PlaceboOut | None:
    """The same rule on the same companies with the value/price ratio shuffled between them (each stock keeps its own price path
    driving the signal), plus a dip-buying control with no model information: what luck, the company list and buying dips give."""
    o = svc.placebo(_tickers(tickers), _policy(slots, buy_below, sell_above, w_conviction, sector_cap, invert, cost, max_drift), years if years in HORIZONS else 5, scope, universe, pit_members)
    if o is None:
        return None
    real, runs, dip = o
    n = len(runs)
    return PlaceboOut(years=years if years in HORIZONS else 5, rule_return=real, placebo_median=runs[n // 2], placebo_p10=runs[n // 10],
                      placebo_p90=runs[min(n - 1, n * 9 // 10)], beats=sum(r < real for r in runs), runs=n,
                      p_value=(1 + sum(r >= real for r in runs)) / (n + 1), dip_return=dip)


@router.get("/portfolio-backtest/walk/{ticker}", response_model=WalkOut)
def walk(svc: Svc, ticker: Ticker, years: Annotated[int, Query()] = 5) -> WalkOut:
    """Price and value of one stock already in the backtest (empty if it has not been loaded)."""
    pts = [WalkPointOut(date=d, close=c, bear=b, value=v, bull=u) for d, c, b, v, u in svc.stock_walk(ticker, years if years in HORIZONS else 5)]
    step = max(-(-len(pts) // MAX_POINTS), 1)
    return WalkOut(ticker=ticker.upper(), points=pts[::step] + ([pts[-1]] if pts and (len(pts) - 1) % step else []))


TODAY_CAUTION = ("Not investment advice. This applies the Backtest rule to today's prices and to the latest value Mosa computed at the most recent "
                 "quarter-end, so the value can be up to three months older than the price and is not a fresh valuation. The Backtest tab shows "
                 "the rule is in-sample and unproven: it is tested only on today's survivors. A list of cheap stocks is also a list of stocks "
                 "the market currently doubts. Equal weight, no costs or taxes.")
VALUE_SOURCE = "Latest point-in-time value row (quarter-end) from the same history the backtest uses; reliable companies only."


class PickOut(BaseModel):
    ticker: str
    sector: str
    price: float
    price_date: date
    value_asof: date
    bear: float
    value: float
    bull: float
    discount: float  # 1 - price/value
    upside: float  # value/price - 1
    score: float
    weight: float
    sell_target: float


class MissOut(BaseModel):
    ticker: str
    sector: str
    price: float
    value: float
    discount: float
    reason: str


class TodayOut(BaseModel):
    as_of: date | None
    value_source: str = VALUE_SOURCE
    picks: list[PickOut]
    near_misses: list[MissOut]
    candidates: int
    qualified: int
    slots: int
    cash_weight: float
    sector_mix: dict[str, float]
    skipped: dict[str, str]
    pending: list[str]
    scopes: dict[str, int]
    caution: str = TODAY_CAUTION


@router.get("/portfolio/today", response_model=TodayOut)
def portfolio_today(svc: Svc, tickers: str | None = None, slots: Annotated[int, Query(ge=1, le=50)] = 10, buy_below: Level = 0.2, sell_above: Level = 0.2,
                    w_conviction: Annotated[float, Query(ge=0, le=5)] = 0.0, sector_cap: Annotated[int | None, Query(ge=1, le=50)] = None,
                    scope: Scope = "all", max_drift: Drift = None, universe: UniverseQ = DEFAULT_UNIVERSE) -> TodayOut:
    """What the backtest rule would hold if it started today: qualifying stocks ranked by the policy score, filled up to `slots`
    under the sector cap, equal weight (unfilled slots stay cash). Tickers still being prepared come back as `pending`."""
    p = _policy(slots, buy_below, sell_above, w_conviction, sector_cap, max_drift=max_drift)
    r = svc.today(_tickers(tickers), p, scope, universe=universe)
    w = 1 / slots
    picks = [PickOut(ticker=c.ticker, sector=c.sector, price=c.price, price_date=c.price_date, value_asof=c.value_asof, bear=c.bear,
                     value=c.value, bull=c.bull, discount=1 - c.price / c.value, upside=c.value / c.price - 1, score=c.score,
                     weight=w, sell_target=c.value * (1 + sell_above)) for c in r.picks]
    mix: dict[str, float] = {}
    for c in picks:
        mix[c.sector] = mix.get(c.sector, 0) + w
    return TodayOut(as_of=r.as_of, picks=picks, near_misses=[MissOut(ticker=c.ticker, sector=c.sector, price=c.price, value=c.value, discount=1 - c.price / c.value, reason=why) for c, why in r.near_misses],
                    candidates=r.candidates, qualified=r.qualified, slots=slots, cash_weight=max(0.0, 1 - w * len(picks)), sector_mix=mix,
                    skipped=r.skipped, pending=r.pending, scopes=r.scopes)
