"""Portfolio value-vs-price backtest: the simulator (app.backtest.portfolio) over many tickers and four horizons.

Value histories (15 years, quarterly) are slow, so they are built in the background and kept on disk by
ValueHistoryService; a request only uses tickers that are ready and reports the rest as `pending`, so the page can
poll. "Market" is the reliable-ticker universe file (app/backtest/market_universe.csv).
"""
import csv
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path

from app.backtest.portfolio import Day, Market, Policy, Result, Stock, dip_control, equal_weight_hold, hold_one, shuffled, simulate
from app.backtest import membership as membership_mod, survivorship
from app.backtest.valuewalk import MAX_VALUE_AGE_DAYS
from app.repositories.market_data import MarketData
from app.services.value_history import ValueHistoryService

HORIZONS = (1, 3, 5, 10)
LEVELS = (0.0, 0.1, 0.2, 0.3)
HISTORY_YEARS = 15  # values and signal-test prices; structured SEC filings start around 2009-2011, so longer adds almost nothing
INDICES = {"SPY": "S&P 500", "RSP": "S&P 500 equal weight", "QQQ": "Nasdaq 100"}
PLACEBO_RUNS = 200
SWEEP_SLOTS = (5, 10, 20)
SWEEP_RANKS = (0.0, 1.0)
EARLY_SHARE = 0.6  # the sweep's first part of the window. NOT a training set: nothing is fitted on it; both parts use the same companies and the same value model
SWEEP_SIZE = len(SWEEP_SLOTS) * len(SWEEP_RANKS) * len(LEVELS) ** 2  # settings tried on the same data
UNIVERSE_FILE = Path(__file__).resolve().parents[1] / "backtest" / "market_universe.csv"
MEMBERS_FILE = UNIVERSE_FILE.with_name("index_members.csv")
UNFILTERED_FILE = UNIVERSE_FILE.with_name("market_universe_unfiltered.csv")
PREREG_FILE = UNIVERSE_FILE.with_name("preregistered_universe.csv")
META_FILE = UNIVERSE_FILE.with_name("market_universe_meta.json")
POOL_FILE = UNIVERSE_FILE.with_name("survivorship_pool.json")
# filtered: reliable today AND pit_over_live within 0.5x-2x (a hindsight filter); unfiltered: reliable today, no value-vs-live filter;
# preregistered: largest by revenue in a fixed year before the window, no reliability filter (still only tickers that exist today, see scripts/make_preregistered_universe.py)
# sp500_all: every current S&P 500 member (index_members.csv), no reliability filter; a name is kept even if some quarters are unusable (those points are skipped, the staleness cap covers the gap)
BASE_UNIVERSES = ("unfiltered", "filtered", "preregistered")
UNIVERSES = BASE_UNIVERSES + ("sp500_all",)
DEFAULT_UNIVERSE = "unfiltered"
PIT_FIRST_BAR_DAYS = 30  # a series that starts later than this after the name joined the index is another company's (recycled ticker) or truncated: rejected
PIT_BIAS = ("Names that cannot be priced or valued are left out, not guessed. They are mostly companies acquired at a premium (their exit return is missing, "
            "which flatters neither side but removes some good outcomes) plus some failures (removing bad outcomes, flattering both rule and benchmark). "
            "Survivorship is reduced, not removed. A held stock that stops trading is assumed to lose 100% (see METHOD), which is harsh for acquired names.")
SCOPES = ("all", "sp500", "nasdaq100", "both")  # both = in either index


def load_universe(path: Path = UNIVERSE_FILE) -> dict[str, str]:
    with open(path, newline="") as f:
        return {r["ticker"]: r["sector"] for r in csv.DictReader(f)}


def load_universes(universe: dict[str, str] | None = None) -> dict[str, dict[str, str]]:
    """mode -> {ticker: sector} for the file-based modes (sp500_all is derived from the members in the service). An injected universe stands in for every one (tests)."""
    if universe is not None:
        return {m: universe for m in BASE_UNIVERSES}
    return {"filtered": load_universe(), "unfiltered": load_universe(UNFILTERED_FILE), "preregistered": load_universe(PREREG_FILE)}


def load_members(path: Path = MEMBERS_FILE) -> dict[str, tuple[bool, bool]]:
    """ticker -> (in the S&P 500, in the Nasdaq-100), today's membership (scripts/make_index_members.py)."""
    with open(path, newline="") as f:
        return {r["ticker"]: (r["sp500"] == "1", r["nasdaq100"] == "1") for r in csv.DictReader(f)}


def missing_pool(mode: str) -> tuple[int, int, str]:
    """(names with no current ticker, pool they were counted in, note) for a universe: the survivorship gap that is measured, not fixed."""
    d = json.loads(POOL_FILE.read_text())[mode]
    return d["missing"], d["pool"], d["note"]


def skip_category(reason: str) -> str:
    """A skip reason (the history's last unusable-quarter reason, or an exception) as a short, countable label."""
    r = reason.lower()
    if r.startswith("model unsupported"):
        return "unsupported: REIT or insurer (no model built)"
    if r.startswith("model residual_income"):
        return "unsupported: bank/broker (residual-income model, history builder is fcff-only)"
    if "no us-gaap" in r or "ifrs" in r:
        return "foreign filer (IFRS / no US-GAAP facts)"
    if "share count" in r:
        return "missing or unreliable share count"
    if "no fiscal year reported" in r:
        return "no recent annual filing"
    if "value not positive" in r:
        return "value never positive"
    if "no price" in r:
        return "no price history"
    if re.match(r"\w*(error|exception)\w*:", r, re.I) or "no value history" in r:
        return "data error / no value history"
    return "other: " + reason[:60]


@dataclass(frozen=True)
class HorizonResult:
    years: int
    start: date  # first day actually walked: later than asked when the data is shorter
    portfolio: Result
    benchmark: Result
    indices: dict[str, Result] = field(default_factory=dict)  # symbol -> buy-and-hold over the same days


@dataclass(frozen=True)
class PortfolioBacktest:
    used: list[str]
    skipped: dict[str, str]
    pending: list[str]
    horizons: list[HorizonResult] = field(default_factory=list)
    sectors: dict[str, str] = field(default_factory=dict)
    scopes: dict[str, int] = field(default_factory=dict)  # companies in the market list per scope
    universe: dict = field(default_factory=dict)  # which list was used and how many names each hindsight filter removed (universe_info)
    delisted: dict[str, date] = field(default_factory=dict)  # used tickers whose last bar is well before the newest bar: ticker -> last bar
    bound: list[tuple[int, float, list[survivorship.PortfolioScenario]]] = field(default_factory=list)  # (years, f, scenarios): survivorship sensitivity
    missing: tuple[int, int, str] = (0, 0, "")  # see missing_pool


@dataclass(frozen=True)
class Candidate:
    ticker: str
    sector: str
    price: float
    price_date: date
    value_asof: date
    bear: float
    value: float
    bull: float
    score: float
    drift: float | None


@dataclass(frozen=True)
class TodayPortfolio:
    as_of: date | None
    picks: list[Candidate]
    near_misses: list[tuple[Candidate, str]]  # qualified but not chosen, or just short of the buy line, with why
    candidates: int  # companies with a value and a price
    qualified: int
    skipped: dict[str, str]
    pending: list[str]
    sectors: dict[str, str]
    scopes: dict[str, int]


@dataclass(frozen=True)
class SweepRow:
    slots: int
    w_conviction: float
    buy_below: float
    sell_above: float
    full: Result
    first: Result  # first 60% of the window
    last: Result  # last 40%, a fresh portfolio: a setting that wins in both halves is not just one lucky stretch


@dataclass(frozen=True)
class Sweep:
    years: int
    split: date
    rows: list[SweepRow]  # best whole-window return first
    benchmark: tuple[float, float, float]  # holding the same companies: full, first, last


class PortfolioBacktestService:
    def __init__(self, history: ValueHistoryService, market: MarketData, *, universe: dict[str, str] | None = None,
                 today=date.today, background: bool = True, members: dict[str, tuple[bool, bool]] | None = None, pit: membership_mod.Membership | None = None):
        self._history, self._market, self._today = history, market, today
        self._universes = load_universes(universe)
        self._sectors = {t: sec for u in self._universes.values() for t, sec in u.items()}
        self._background = background
        self._members = load_members() if members is None else members
        self._universes["sp500_all"] = {t: self._sectors.get(t, "Unknown") for t, (sp, _) in sorted(self._members.items()) if sp}
        self._sectors = self._universes["sp500_all"] | self._sectors  # known sectors win; the rest are filled from the history (runner.sector)
        self._pit = membership_mod.load() if pit is None else pit
        self._pit_skipped: dict[str, str] = {}  # point-in-time names whose prices failed the sanity check: ticker -> reason
        self._stocks: dict[str, Stock] = {}
        self._long: dict[str, Stock] = {}  # the same stocks with every price since the first value, for the signal test
        self._skipped: dict[str, str] = {}
        self._queued: set[str] = set()
        self._day = today()
        self._pool: ThreadPoolExecutor | None = None
        self._index_days: dict[str, list[Day]] = {}
        self._sweeps: dict[tuple, Sweep] = {}
        self._placebos: dict[tuple, tuple[float, list[float], float]] = {}

    # -- loading -------------------------------------------------------------------------------------------------
    def _pit_reject(self, t: str) -> str | None:
        """Why this ever-member's price series cannot be trusted (None = fine). Checked before the slow SEC history is built."""
        try:
            bars = self._market.prices(membership_mod.DATA_ALIAS.get(t, t)).bars
        except Exception as e:
            return f"no prices: {type(e).__name__}"
        if not bars:
            return "no prices"
        return self._late_start(t, bars[0].date)

    def _late_start(self, t: str, first_bar: date) -> str | None:
        join = self._pit.joined[t]
        if (first_bar - join).days > PIT_FIRST_BAR_DAYS:
            return f"recycled-ticker risk: first bar {first_bar} is over {PIT_FIRST_BAR_DAYS} days after joining the index ({join})"
        return None

    def _build(self, t: str, pit: bool = False) -> None:
        try:
            if pit and (why := self._pit_reject(t)):
                self._pit_skipped[t] = why
                return
            h = self._history.get(t, HISTORY_YEARS)
            if not h.points:
                self._skipped[t] = h.reason or "no value history"
                return
            bars = self._market.prices(t).bars
            if self._sectors.get(t, "Unknown") == "Unknown" and h.sector:
                self._sectors[t] = h.sector
            stock = Stock(t, self._sectors.get(t, "Unknown"), [(b.date, b.close, b.adj_close) for b in bars],
                          [(p.asof, p.bear, p.blended, p.bull) for p in h.points])
            px = self._history.prices(t)  # market bars cover only 10 years; the signal test reaches further back
            self._long[t] = replace(stock, days=[x for x in zip(px.dates, px.close, px.adj_close) if x[0] >= h.points[0].asof])
            self._stocks[t] = stock  # last: this is what marks the ticker ready
        except Exception as e:  # one broken ticker must not stop the rest (DataError, network)
            self._skipped[t] = f"{type(e).__name__}: {e}"[:200]
        finally:
            self._queued.discard(t)

    def _submit(self, t: str, pit: bool = False) -> None:
        if t in self._queued:
            return
        self._queued.add(t)
        if self._pool is None:
            self._pool = ThreadPoolExecutor(max_workers=2)  # ponytail: two workers keep us under the SEC and Yahoo rate limits
        self._pool.submit(self._build, t, pit)

    def universe_info(self, mode: str, scope: str = "all") -> dict:
        """The list in use and what the steps before it removed. Every step is a hindsight filter: today's tickers only,
        rated reliable today, and (filtered mode) value history within 0.5x-2x of the live value."""
        u = self._universes[mode]
        info = {"mode": mode, "size": len(u), "scope": scope, "removed_by_scope": len(u) - sum(self._in_scope(t, scope) for t in u),
                "sizes": {k: len(v) for k, v in self._universes.items()}}
        try:
            meta = json.loads(META_FILE.read_text())
        except (OSError, ValueError):
            meta = {}
        if mode == "sp500_all":
            info.update(reliability_filter=False, note="today's S&P 500 members only: names that left the index are absent and membership is not point-in-time; no reliability filter")
        if mode in ("filtered", "unfiltered") and meta:  # counts from the report the lists were built from
            info.update(candidates=meta["candidates"], removed_not_reliable_fcff=meta["removed_not_reliable_fcff"])
            if mode == "filtered":
                info["removed_pit_over_live"] = meta["removed_pit_over_live"]
        return info

    def funnel(self, universe: str, scope: str, tickers, stocks, skipped, pending) -> dict:
        """universe_info plus requested -> built, with skips counted by reason (never silently dropped); market lists only."""
        info = self.universe_info(universe, scope)
        if not tickers:
            info.update(requested=len(stocks) + len(skipped) + len(pending), built=len(stocks), pending=len(pending),
                        skipped_by_reason=dict(Counter(skip_category(r) for r in skipped.values()).most_common()))
        return info

    def _in_scope(self, t: str, scope: str) -> bool:
        sp, nq = self._members.get(t, (False, False))
        return {"all": True, "sp500": sp, "nasdaq100": nq, "both": sp or nq}[scope]

    def scope_sizes(self, mode: str = DEFAULT_UNIVERSE) -> dict[str, int]:
        return {k: sum(self._in_scope(t, k) for t in self._universes[mode]) for k in SCOPES}

    def member_fn(self, pit_members: bool):
        """The eligibility test for simulate/equal_weight_hold/the IC panel, or None when the toggle is off."""
        return self._pit.is_member if pit_members else None

    def pit_info(self, used: list[str], skipped: dict[str, str], pending: list[str]) -> dict:
        """What the point-in-time list could and could not price and value, with reasons (never silently dropped)."""
        reasons: dict[str, int] = {}
        for t, why in skipped.items():
            k = why.split(":")[0] if why.startswith(("no prices", "recycled-ticker")) else ("unsupported model (financials etc.)" if why.startswith("model ") else "no SEC facts / unusable filings / no value history")
            reasons[k] = reasons.get(k, 0) + 1
        names = [*used, *skipped, *pending]
        lv = [t for t in names if self._pit.leaver(t)]
        return {"ever_members": len(names), "used": len(used), "pending": len(pending), "skipped": len(skipped), "skipped_reasons": reasons,
                "leavers": len(lv), "leavers_used": sum(t in used for t in lv), "bias": PIT_BIAS}

    def _stocks_for(self, tickers: list[str] | None, scope: str = "all", universe: str = DEFAULT_UNIVERSE, pit_members: bool = False) -> tuple[list[Stock], dict[str, str], list[str]]:
        if self._today() != self._day:  # a new day: histories and prices are stale
            self._pit_skipped.clear(), self._stocks.clear(), self._long.clear(), self._skipped.clear(), self._index_days.clear(), self._sweeps.clear(), self._placebos.clear()
            self._day = self._today()
        if pit_members and not tickers:  # every name that was ever a member in the longest window; scope/universe do not apply
            names = self._pit.ever(self._start(HISTORY_YEARS), self._today())
        else:
            names = [t.upper() for t in tickers] if tickers else [t for t in self._universes[universe] if self._in_scope(t, scope)]
        pit = pit_members and not tickers
        for t in names:
            if t not in self._stocks and t not in self._skipped and t not in self._pit_skipped:
                if self._background:
                    self._submit(t, True) if pit else self._submit(t)  # (the plain call keeps tests that stub _submit(t) working)
                else:
                    self._build(t, pit)
        if pit:  # a stock built earlier by a non-point-in-time run gets the same check
            for t in names:
                if t in self._stocks and self._stocks[t].days and t not in self._pit_skipped and (why := self._late_start(t, self._stocks[t].days[0][0])):
                    self._pit_skipped[t] = why
        used = [self._stocks[t] for t in names if t in self._stocks and t not in self._pit_skipped]
        skipped = {t: self._skipped[t] for t in names if t in self._skipped}
        skipped |= {t: self._pit_skipped[t] for t in names if t in self._pit_skipped}
        pending = [t for t in names if t not in self._stocks and t not in self._skipped and t not in self._pit_skipped]
        return used, skipped, pending

    def long_history(self, stocks: list[Stock]) -> list[Stock]:
        """Loaded stocks with their long price series instead of the market bars."""
        return [self._long[s.ticker] for s in stocks]

    # -- runs ----------------------------------------------------------------------------------------------------
    def _start(self, years: int) -> date:
        return date.fromordinal(self._today().toordinal() - round(365.25 * years))

    def _index(self, symbol: str) -> list[Day] | None:
        if symbol not in self._index_days:
            try:
                self._index_days[symbol] = [(b.date, b.close, b.adj_close) for b in self._market.prices(symbol).bars]
            except Exception:  # an index that cannot be fetched is left out of the comparison, never fatal
                return None
        return self._index_days[symbol]

    def get(self, tickers: list[str] | None, policy: Policy, scope: str = "all", universe: str = DEFAULT_UNIVERSE, pit_members: bool = False) -> PortfolioBacktest:
        stocks, skipped, pending = self._stocks_for(tickers, scope, universe, pit_members)
        info = self.funnel(universe, scope, tickers, stocks, skipped, pending)
        mem = self.member_fn(pit_members)
        if pit_members and not tickers:
            info["pit"] = self.pit_info([s.ticker for s in stocks], skipped, pending)
        if not stocks:
            return PortfolioBacktest([], skipped, pending, scopes=self.scope_sizes(universe), universe=info)
        m = Market(stocks)
        out = []
        for y in HORIZONS:
            s = self._start(y)
            p, b = simulate(m, policy, start=s, member=mem), equal_weight_hold(m, start=s, member=mem)
            if p.equity:
                idx = {k: hold_one(d, p.equity[0][0], p.equity[-1][0]) for k in INDICES if (d := self._index(k))}
                out.append(HorizonResult(y, p.equity[0][0], p, b, idx))
        miss, bound = missing_pool(universe), []
        if not tickers and not pit_members:  # a hand-picked list has no missing count; the point-in-time list reports its own (info["pit"])
            f = survivorship.missing_fraction(miss[0], miss[1] - miss[0])  # missing / pool, the same at every horizon
            bound = [(h.years, f, survivorship.adjust_portfolio(h.portfolio.total_return, h.benchmark.total_return, f)) for h in out]
        return PortfolioBacktest([s.ticker for s in stocks], skipped, pending, out, {s.ticker: s.sector for s in stocks}, self.scope_sizes(universe), info, m.delisted, bound, miss)

    def today(self, tickers: list[str] | None, p: Policy, scope: str = "all", near: float = 0.05, max_near: int = 10, universe: str = DEFAULT_UNIVERSE) -> TodayPortfolio:
        """Day one: the backtest's entry rule applied to each stock's latest close and latest point-in-time value row
        (not a live re-valuation). Qualify: close <= value*(1-buy_below) and, if set, the value moved <= max_drift in a year."""
        stocks, skipped, pending = self._stocks_for(tickers, scope, universe)
        cands, almost, as_of = [], [], None
        for s in stocks:
            if not s.days or not s.values or s.values[-1][2] <= 0:
                continue
            d, close, _ = s.days[-1]
            as_of = max(as_of or d, d)
            asof, bear, value, bull = s.values[-1]
            if (d - asof).days > MAX_VALUE_AGE_DAYS:  # the latest quarters were skipped: a stale value is not a live pick
                continue
            dr = s.drift.get(d)
            c = Candidate(s.ticker, s.sector, close, d, asof, bear, value, bull,
                          p.w_discount * (1 - close / value) + p.w_conviction * (bear / close - 1) + p.w_quality * s.quality, dr)
            if close <= value * (1 - p.buy_below):
                if p.max_drift is None or (dr is not None and abs(dr) <= p.max_drift):
                    cands.append(c)
                else:
                    almost.append((c, "value moved too much over the last year" if dr is not None else "less than a year of value history"))
            elif close <= value * (1 - p.buy_below + near):
                almost.append((c, f"price is {close / value - 1 + p.buy_below:.1%} short of the buy line"))
        picks, n_sec, misses = [], {}, []
        for c in sorted(cands, key=lambda c: -c.score):
            if len(picks) >= p.slots:
                misses.append((c, f"ranked below the {p.slots} slots"))
            elif p.sector_cap is not None and n_sec.get(c.sector, 0) >= p.sector_cap:
                misses.append((c, f"sector cap ({p.sector_cap} in {c.sector})"))
            else:
                picks.append(c)
                n_sec[c.sector] = n_sec.get(c.sector, 0) + 1
        almost.sort(key=lambda x: -x[0].score)
        return TodayPortfolio(as_of, picks,
                              (misses + almost)[:max_near], sum(1 for s in stocks if s.values and s.days), len(cands), skipped, pending,
                              {s.ticker: s.sector for s in stocks}, self.scope_sizes(universe))

    def sweep(self, tickers: list[str] | None, policy: Policy, years: int, scope: str = "all", universe: str = DEFAULT_UNIVERSE, pit_members: bool = False) -> Sweep | None:
        """Every combination of slots, ranking and thresholds over the window, each also run on its first 60% and last 40%.
        All SWEEP_SIZE settings are tried on the same data and ranked by whole-window result, so the top rows are partly luck."""
        stocks, _, pending = self._stocks_for(tickers, scope, universe, pit_members)
        if not stocks:
            return None
        mem = self.member_fn(pit_members)
        key = (tuple(s.ticker for s in stocks), years, policy.sector_cap, policy.invert, policy.cost, policy.max_drift, pit_members)
        if key in self._sweeps:
            return self._sweeps[key]
        m = Market(stocks)
        start = self._start(years)
        days = m.window(start, None)
        if len(days) < 10:
            return None
        split = days[int(len(days) * EARLY_SHARE)]
        after = next(d for d in days if d > split)
        rows = []
        for n in SWEEP_SLOTS:
            for w in SWEEP_RANKS:
                for b in LEVELS:
                    for s in LEVELS:
                        p = replace(policy, slots=n, w_conviction=w, buy_below=b, sell_above=s)
                        rows.append(SweepRow(n, w, b, s, simulate(m, p, start=start, member=mem), simulate(m, p, start=start, end=split, member=mem), simulate(m, p, start=after, member=mem)))
        rows.sort(key=lambda r: -r.full.total_return)
        bm = (equal_weight_hold(m, start=start, member=mem).total_return, equal_weight_hold(m, start=start, end=split, member=mem).total_return, equal_weight_hold(m, start=after, member=mem).total_return)
        out = Sweep(years, split, rows, bm)
        if not pending:  # a partial run would be cached as if it were complete
            self._sweeps[key] = out
        return out

    def placebo(self, tickers: list[str] | None, policy: Policy, years: int, scope: str = "all", universe: str = DEFAULT_UNIVERSE, pit_members: bool = False) -> tuple[float, list[float], float] | None:
        """(the rule's return, sorted returns of the same rule on PLACEBO_RUNS shuffled value signals, the dip-buying control's return).
        Shuffled: each company's value is another company's value/price ratio times its own price (see portfolio.shuffled), so
        only the information in the value is removed. Dip control: the company's own price three months earlier as its "value"."""
        stocks, _, pending = self._stocks_for(tickers, scope, universe, pit_members)
        if len(stocks) < 2:
            return None
        mem = self.member_fn(pit_members)
        key = (tuple(s.ticker for s in stocks), years, policy, pit_members)
        if key in self._placebos:
            return self._placebos[key]
        start = self._start(years)
        real = simulate(Market(stocks), policy, start=start, member=mem).total_return
        runs = sorted(simulate(Market(shuffled(stocks, i)), policy, start=start, member=mem).total_return for i in range(PLACEBO_RUNS))
        dip = simulate(Market(dip_control(stocks)), policy, start=start, member=mem).total_return
        if not pending:
            self._placebos[key] = (real, runs, dip)
        return real, runs, dip

    def stock_walk(self, ticker: str, years: int) -> list[tuple[date, float, float, float, float]]:
        """(date, close, bear, value, bull) for one already-loaded stock over the horizon, to draw a trade against its value.
        A ticker that is not loaded yet (e.g. the server restarted while the page kept its trades) is loaded now, from the
        on-disk histories; one that cannot be loaded gives []: nothing to draw."""
        t = ticker.upper()
        if t not in self._stocks and t not in self._skipped:
            self._build(t)
        st = self._stocks.get(t)
        if st is None:
            return []
        start = self._start(years)
        return [(d, r[0], r[2], r[3], r[4]) for d, r in sorted(st.rows.items()) if d >= start]
