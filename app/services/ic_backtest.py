"""Signal quality (IC) over the same warmed-up stocks as the portfolio backtest.

Reuses PortfolioBacktestService for loading: it builds value histories in the background and reports `pending` and
`skipped` the same way, so the page polls until the market list is ready. All statistics are in app.backtest.ic.
"""
from dataclasses import dataclass, field
from datetime import date
from statistics import median

from app.backtest import ic, survivorship
from app.services.portfolio_backtest import DEFAULT_UNIVERSE, PortfolioBacktestService, missing_pool


@dataclass(frozen=True)
class HorizonIc:
    months: int
    raw: ic.Summary
    non_overlap: ic.Summary
    sector_neutral: ic.Summary
    series: list[tuple[date, float, float | None, int]]  # date, IC, sector-neutral IC, names
    quantiles: ic.Quantiles | None
    ec_n: int  # stocks with a slope
    ec_share_positive: float | None
    ec_median_beta: float | None
    ec_median_half_life: float | None


@dataclass(frozen=True)
class SectorCell:
    months: int
    mean_ic: float | None  # None: fewer than MIN_SECTOR_DATES dates with MIN_SECTOR_NAMES names
    n_dates: int


@dataclass(frozen=True)
class SectorRow:
    sector: str
    tickers: int
    cells: list[SectorCell]


@dataclass(frozen=True)
class StockRow:
    ticker: str
    sector: str
    points: int
    slopes: list[ic.EcSlope]  # per horizon, in HORIZONS order


@dataclass(frozen=True)
class IcBacktest:
    used: list[str]
    skipped: dict[str, str]
    pending: list[str]
    dates: int = 0
    first: date | None = None
    last: date | None = None
    horizons: list[HorizonIc] = field(default_factory=list)
    sectors: list[SectorRow] = field(default_factory=list)
    stocks: list[StockRow] = field(default_factory=list)
    bound: list[survivorship.IcScenario] = field(default_factory=list)
    missing: tuple[int, int, str] = (0, 0, "")
    universe: dict = field(default_factory=dict)


def _med(x: list[float]) -> float | None:
    return median(x) if x else None


def analyse(stocks, member=None) -> tuple[int, date | None, date | None, list[HorizonIc], list[SectorRow], list[StockRow]]:
    """`member(ticker, date)`: keep only observations of stocks that were index members on that quarter-end (the date's cross-section)."""
    panel = ic.build_panel(stocks)
    if member:
        panel = [o for o in panel if member(o.ticker, o.asof)]
    ds = sorted({o.asof for o in panel})
    slopes = ic.stock_slopes(panel)
    horizons = []
    for m in ic.HORIZONS:
        raw, sn = ic.ic_series(panel, m), {d: c for d, c, _ in ic.ic_series(panel, m, sector_neutral=True)}
        x = [c for _, c, _ in raw]
        betas = [s[m].beta for s in slopes.values() if s[m].beta is not None]
        hls = [s[m].half_life_months for s in slopes.values() if s[m].half_life_months is not None]
        horizons.append(HorizonIc(
            m, ic.summarize(x, m), ic.summarize(ic.non_overlapping(x, m), 3), ic.summarize(list(sn.values()), m),
            [(d, c, sn.get(d), n) for d, c, n in raw], ic.quantile_spread(panel, m),
            len(betas), sum(b > 0 for b in betas) / len(betas) if betas else None, _med(betas), _med(hls)))
    sector_of = {s.ticker: s.sector for s in stocks}
    rows = []
    for sec in sorted(set(sector_of.values())):
        cells = []
        for m in ic.HORIZONS:
            s = ic.ic_series(panel, m, sector=sec)
            cells.append(SectorCell(m, sum(c for _, c, _ in s) / len(s) if len(s) >= ic.MIN_SECTOR_DATES else None, len(s)))
        rows.append(SectorRow(sec, sum(v == sec for v in sector_of.values()), cells))
    pts = {t: 0 for t in sector_of}
    for o in panel:
        pts[o.ticker] += 1
    srows = [StockRow(t, sector_of[t], pts[t], [s[m] for m in ic.HORIZONS]) for t, s in slopes.items()]
    return len(ds), ds[0] if ds else None, ds[-1] if ds else None, horizons, rows, srows


class IcBacktestService:
    def __init__(self, portfolio: PortfolioBacktestService):
        self._portfolio = portfolio

    def get(self, tickers: list[str] | None, scope: str = "all", universe: str = DEFAULT_UNIVERSE, pit_members: bool = False) -> IcBacktest:
        stocks, skipped, pending = self._portfolio._stocks_for(tickers, scope, universe, pit_members)  # same loader and warm-up as the portfolio backtest
        info = self._portfolio.funnel(universe, scope, tickers, stocks, skipped, pending)
        if pit_members and not tickers:
            info["pit"] = self._portfolio.pit_info([s.ticker for s in stocks], skipped, pending)
        if not stocks:
            return IcBacktest([], skipped, pending, universe=info)
        stocks = self._portfolio.long_history(stocks)
        n, first, last, horizons, sectors, rows = analyse(stocks, self._portfolio.member_fn(pit_members))
        sv, miss = [], (0, 0, "")
        if not tickers and not pit_members:  # the bound needs the universe's missing count; a hand-picked list has none
            miss = missing_pool(universe)
            panel = ic.build_panel(stocks)
            f = survivorship.missing_fraction(miss[0], miss[1] - miss[0])  # missing / pool, the same at every horizon
            for h in horizons:
                sv += survivorship.adjust_ic(panel, h.months, f)
        return IcBacktest([s.ticker for s in stocks], skipped, pending, n, first, last, horizons, sectors, rows, sv, miss, info)
