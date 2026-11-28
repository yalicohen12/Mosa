from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.backtest.pit import PriceSeries
from app.backtest.portfolio import Policy
from app.services.portfolio_backtest import PortfolioBacktestService
from app.services.value_history import ValueHistory, ValuePoint

TODAY = date(2026, 11, 21)
START = TODAY - timedelta(days=400)


POINTS = [ValuePoint(START + timedelta(days=90 * k), 100, 80, 100, 120, 100) for k in range(5)]  # refreshed quarterly so no value goes stale


class Hist:
    """Value 100 always (bear 80, bull 120); an unknown ticker has no points."""

    def __init__(self, ready=None):
        self.ready, self.gets = ready if ready is not None else set(), []

    def peek(self, t, years=5):
        return self._h(t) if t in self.ready else None

    def prices(self, t):
        bars = Mkt().prices(t).bars
        return PriceSeries([b.date for b in bars], [b.close for b in bars], [b.adj_close for b in bars])

    def get(self, t, years=5):
        self.gets.append(t)
        self.ready.add(t)
        return self._h(t)

    def _h(self, t):
        if t == "NOVAL":
            return ValueHistory(t, [], "model residual_income")
        return ValueHistory(t, POINTS)


class Mkt:
    def prices(self, t):
        closes = [100 + (i % 2) * 0 if t != "CHEAP" else (70 if i < 200 else 100) for i in range(400)]
        bars = [SimpleNamespace(date=START + timedelta(days=i), close=c, adj_close=c) for i, c in enumerate(closes)]
        return SimpleNamespace(bars=bars)


MEMBERS = {"CHEAP": (True, False), "FLAT": (False, True), "NOVAL": (True, True)}  # (S&P 500, Nasdaq-100)


def svc(ready=None):
    s = PortfolioBacktestService(Hist(ready), Mkt(), universe={"CHEAP": "Tech", "FLAT": "Tech", "NOVAL": "Fin"}, today=lambda: TODAY, background=False, members=MEMBERS)
    return s


def test_runs_all_horizons_and_reports_coverage():
    r = svc().get(["CHEAP", "FLAT", "NOVAL"], Policy(slots=2, buy_below=0.2, sell_above=0.2))
    assert [h.years for h in r.horizons] == [1, 3, 5, 10]
    assert r.used == ["CHEAP", "FLAT"] and r.skipped == {"NOVAL": "model residual_income"} and r.pending == []
    h1 = r.horizons[0]
    assert h1.portfolio.trades[0].ticker == "CHEAP" and h1.portfolio.total_return > 0
    assert h1.benchmark is not None


def test_market_means_the_universe_file_tickers():
    r = svc().get(None, Policy(slots=1))
    assert set(r.used) == {"CHEAP", "FLAT"}


def test_not_ready_tickers_are_pending_and_never_block(monkeypatch):
    s = PortfolioBacktestService(Hist(), Mkt(), universe={"CHEAP": "Tech"}, today=lambda: TODAY, background=True)
    s._submit = lambda t: s._queued.add(t)  # do not start threads in the test
    r = s.get(["CHEAP"], Policy(slots=1))
    assert r.pending == ["CHEAP"] and r.used == [] and r.horizons == []


def test_endpoints_shape():
    from fastapi.testclient import TestClient

    from app.container import build_container, get_container
    from app.main import app

    c = build_container()
    c.portfolio = svc()
    app.dependency_overrides[get_container] = lambda: c
    try:
        cl = TestClient(app)
        r = cl.get("/api/portfolio-backtest?tickers=cheap,flat,noval&slots=2").json()
        assert r["used"] == ["CHEAP", "FLAT"] and r["skipped"] == {"NOVAL": "model residual_income"} and r["pending"] == []
        assert [h["years"] for h in r["horizons"]] == [1, 3, 5, 10]
        h = r["horizons"][0]
        assert h["portfolio"]["trades"][0]["ticker"] == "CHEAP" and len(h["portfolio"]["equity"]) <= 262 and h["benchmark"]["trades"] == []
        assert set(h["indices"]) == {"SPY", "RSP", "QQQ"} and r["sectors"]["CHEAP"] == "Tech"
        sw = cl.get("/api/portfolio-backtest/sweep?years=1&tickers=CHEAP,FLAT").json()
        assert len(sw["rows"]) == 96 and {"first_return", "last_return", "slots"} <= set(sw["rows"][0])
        pl = cl.get("/api/portfolio-backtest/placebo?years=1&tickers=CHEAP,FLAT&slots=2").json()
        assert pl["runs"] >= 200 and 0 <= pl["beats"] <= pl["runs"] and 0 < pl["p_value"] <= 1 and "dip_return" in pl and pl["placebo_p10"] <= pl["placebo_median"] <= pl["placebo_p90"]
        assert cl.get("/api/portfolio-backtest?buy_below=2").status_code == 422
    finally:
        app.dependency_overrides.pop(get_container, None)


def test_horizons_carry_index_comparisons_and_sectors():
    r = svc().get(["CHEAP", "FLAT"], Policy(slots=2))
    h = r.horizons[0]
    assert set(h.indices) == {"SPY", "RSP", "QQQ"} and h.indices["SPY"].equity[0][0] == h.start
    assert r.sectors == {"CHEAP": "Tech", "FLAT": "Tech"}


def test_a_missing_index_is_left_out_not_fatal():
    class NoQQQ(Mkt):
        def prices(self, t):
            if t == "QQQ":
                raise RuntimeError("no data")
            return super().prices(t)

    s = PortfolioBacktestService(Hist(), NoQQQ(), universe={"CHEAP": "Tech"}, today=lambda: TODAY, background=False)
    assert set(s.get(["CHEAP"], Policy(slots=1)).horizons[0].indices) == {"SPY", "RSP"}


def test_sweep_covers_slots_ranking_and_thresholds_with_two_sub_periods():
    out = svc().sweep(["CHEAP", "FLAT"], Policy(slots=2), years=1)
    assert len(out.rows) == 3 * 2 * 16 and out.split < TODAY
    row = next(x for x in out.rows if x.slots == 5 and x.w_conviction == 0 and x.buy_below == 0.2 and x.sell_above == 0.2)
    assert row.full.total_return > 0 and row.first.total_return is not None and row.last.total_return is not None
    assert svc().sweep(["CHEAP", "FLAT"], Policy(slots=2), years=1).rows[0] == out.rows[0]


def test_inverted_rule_reaches_the_service_and_api():
    r = svc().get(["CHEAP"], Policy(slots=1))
    assert r.horizons[0].portfolio.trades  # CHEAP trades at 70 against a value of 100
    r2 = svc().get(["CHEAP"], Policy(slots=1, invert=True))
    assert r2.horizons[0].portfolio.trades == []  # nothing is ever 20% above its value
    from fastapi.testclient import TestClient

    from app.container import build_container, get_container
    from app.main import app

    c = build_container()
    c.portfolio = svc()
    app.dependency_overrides[get_container] = lambda: c
    try:
        cl = TestClient(app)
        assert cl.get("/api/portfolio-backtest?tickers=CHEAP&slots=1&invert=true").json()["horizons"][0]["portfolio"]["trades"] == []
        assert len(cl.get("/api/portfolio-backtest/sweep?years=1&tickers=CHEAP&invert=true").json()["rows"]) == 96
    finally:
        app.dependency_overrides.pop(get_container, None)


def test_sweep_cache_is_not_shared_between_the_rule_and_its_inverse():
    s = svc()
    a = s.sweep(["CHEAP", "FLAT"], Policy(slots=2), years=1)
    b = s.sweep(["CHEAP", "FLAT"], Policy(slots=2, invert=True), years=1)
    assert a.rows[0].full.total_return != b.rows[0].full.total_return


def test_scope_narrows_the_market_but_not_chosen_tickers():
    s = svc()
    assert set(s.get(None, Policy(slots=1), scope="sp500").used) == {"CHEAP"}  # NOVAL is in the index but has no value history
    assert set(s.get(None, Policy(slots=1), scope="nasdaq100").used) == {"FLAT"}
    assert set(s.get(None, Policy(slots=1), scope="both").used) == {"CHEAP", "FLAT"}
    assert set(s.get(["FLAT"], Policy(slots=1), scope="sp500").used) == {"FLAT"}  # typed tickers ignore the scope
    assert s.scope_sizes() == {"all": 3, "sp500": 2, "nasdaq100": 2, "both": 3}


def test_scope_reaches_the_api():
    from fastapi.testclient import TestClient

    from app.container import build_container, get_container
    from app.main import app

    c = build_container()
    c.portfolio = svc()
    app.dependency_overrides[get_container] = lambda: c
    try:
        cl = TestClient(app)
        r = cl.get("/api/portfolio-backtest?scope=nasdaq100").json()
        assert r["used"] == ["FLAT"] and r["scopes"] == {"all": 3, "sp500": 2, "nasdaq100": 2, "both": 3}
        assert cl.get("/api/portfolio-backtest?scope=dow").status_code == 422
        assert len(cl.get("/api/portfolio-backtest/sweep?years=1&scope=sp500").json()["rows"]) == 96
    finally:
        app.dependency_overrides.pop(get_container, None)


def test_stock_walk_gives_price_and_value_for_one_ticker_over_a_horizon():
    s = svc()
    s.get(["CHEAP"], Policy(slots=1))  # loads it
    pts = s.stock_walk("cheap", years=1)
    assert pts[0][0] >= TODAY.replace(year=TODAY.year - 1) - timedelta(days=1) and pts[-1][0] == START + timedelta(days=399)
    assert pts[0][1:] == (70, 80.0, 100.0, 120.0)  # close, bear, value, bull
    assert s.stock_walk("NOVAL", years=1) == []  # no value history: nothing to draw, not an error
    assert svc().stock_walk("CHEAP", years=1)[0][1] == 70  # not loaded yet (server restarted): loaded on demand


def test_walk_endpoint():
    from fastapi.testclient import TestClient

    from app.container import build_container, get_container
    from app.main import app

    c = build_container()
    c.portfolio = svc()
    c.portfolio.get(["CHEAP"], Policy(slots=1))
    app.dependency_overrides[get_container] = lambda: c
    try:
        r = TestClient(app).get("/api/portfolio-backtest/walk/CHEAP?years=1").json()
        assert r["ticker"] == "CHEAP" and r["points"][0] == {"date": r["points"][0]["date"], "close": 70, "bear": 80.0, "value": 100.0, "bull": 120.0}
        assert len(r["points"]) <= 262
    finally:
        app.dependency_overrides.pop(get_container, None)


def test_shuffle_gives_each_stock_a_donors_ratio_times_its_own_price_and_never_itself():
    from app.backtest.portfolio import Stock, shuffled
    d = lambda i: START + timedelta(days=i)  # noqa: E731
    mk = lambda t, px, r: Stock(t, "T", [(d(i), px + i, px + i) for i in range(10)], [(d(2), r * (px + 2) * .8, r * (px + 2), r * (px + 2) * 1.2)])  # noqa: E731
    a, b, c = mk("A", 100, 0.5), mk("B", 50, 2.0), mk("C", 10, 3.0)
    ratio = {"A": 0.5, "B": 2.0, "C": 3.0}
    for seed in range(10):
        out = {s.ticker: s for s in shuffled([a, b, c], seed)}
        for s, orig in ((out[t], x) for t, x in (("A", a), ("B", b), ("C", c))):
            assert s.days == orig.days
            (asof, bear, mid, bull), = s.values
            own_close = orig.days[2][1]
            k = mid / own_close  # the donor's ratio, applied to the stock's own close at the as-of
            assert asof == d(2) and k != ratio[s.ticker] and any(abs(k - ratio[o]) < 1e-9 for o in ratio if o != s.ticker)
            assert bear < mid < bull


def test_dip_control_uses_own_price_three_months_earlier():
    from app.backtest.portfolio import Stock, dip_control
    days = [(START + timedelta(days=i), 100.0 + i, 100.0 + i) for i in range(300)]
    a = Stock("A", "T", days, [(START + timedelta(days=200), 40, 50, 60)])
    [(asof, bear, mid, bull)] = dip_control([a])[0].values
    assert mid == 100 + 200 - 91 and bear == pytest.approx(mid * 0.8) and bull == pytest.approx(mid * 1.2)


def test_today_drops_a_stale_latest_value():
    class H(Hist):
        def _h(self, t):
            return ValueHistory(t, [ValuePoint(START, 100, 80, 100, 120, 100)])  # last value ~400 days old

    s = PortfolioBacktestService(H(), Mkt(), universe={"CHEAP": "Tech"}, today=lambda: TODAY, background=False, members={})
    assert s.today(["CHEAP"], Policy(slots=1, buy_below=0.2)).picks == []


def test_placebo_endpoint_reports_the_rule_against_shuffled_runs():
    from app.api.portfolio_backtest import router  # noqa: F401
    from app.services.portfolio_backtest import PLACEBO_RUNS
    r = svc().placebo(["CHEAP", "FLAT"], Policy(slots=2), 1)
    real, runs, dip = r
    assert len(runs) == PLACEBO_RUNS >= 200 and runs == sorted(runs) and isinstance(real, float) and isinstance(dip, float)


def test_today_picks_qualifying_by_score_with_sector_cap_and_misses():
    class H(Hist):
        def _h(self, t):
            return ValueHistory(t, POINTS)

    class M:
        def prices(self, t):
            px = {"A": 60, "B": 70, "C": 75, "D": 85, "E": 95}[t]  # discount 40/30/25/15/5%
            return SimpleNamespace(bars=[SimpleNamespace(date=START + timedelta(days=i), close=px, adj_close=px) for i in range(400)])

    uni = {"A": "Tech", "B": "Tech", "C": "Fin", "D": "Fin", "E": "Fin"}
    s = PortfolioBacktestService(H(), M(), universe=uni, today=lambda: TODAY, background=False, members={})
    r = s.today(None, Policy(slots=2, buy_below=0.2, sector_cap=1))
    assert [c.ticker for c in r.picks] == ["A", "C"] and r.qualified == 3 and r.candidates == 5
    reasons = dict((c.ticker, why) for c, why in r.near_misses)
    assert "sector cap" in reasons["B"] and "short of the buy line" in reasons["D"] and "E" not in reasons
    assert r.as_of == START + timedelta(days=399)


# --- survivorship / delisting / sweep context ---------------------------------------------------------------------------

def test_universe_modes_and_removal_counts():
    from app.services.portfolio_backtest import UNIVERSES, load_universes
    u = load_universes()
    assert set(u) == set(UNIVERSES) - {"sp500_all"} and set(u["filtered"]) <= set(u["unfiltered"])  # the pit_over_live filter only removes names
    r = svc().get(None, Policy(slots=1), "sp500", "unfiltered")  # injected universe: CHEAP, FLAT, NOVAL; S&P members CHEAP, NOVAL
    assert r.universe["mode"] == "unfiltered" and r.universe["size"] == 3 and r.universe["removed_by_scope"] == 1
    real = PortfolioBacktestService(Hist(), Mkt(), today=lambda: TODAY, background=False, members={})
    f, un = real.universe_info("filtered"), real.universe_info("unfiltered")
    assert f["removed_pit_over_live"] == un["size"] - f["size"] and "removed_pit_over_live" not in un


def test_delisted_holding_realises_terminal_loss_instead_of_carrying_the_mark():
    from app.backtest.pit import DELIST_RETURN
    from app.backtest.portfolio import Market, Stock, equal_weight_hold, simulate
    d0 = date(2024, 1, 1)
    days = [(d0 + timedelta(days=i), 100.0, 100.0) for i in range(200)]
    dead = Stock("DEAD", "Tech", days[:50], [(d0, 150.0, 150.0, 150.0)])  # always cheap; stops trading after day 50 of 200
    alive = Stock("LIVE", "Tech", days, [(d0, 100.0, 100.0, 100.0)])  # never cheap
    m = Market([dead, alive])
    assert m.delisted == {"DEAD": days[49][0]}
    r = simulate(m, Policy(slots=1, buy_below=0.2, sell_above=0.5))
    t = r.trades[0]
    assert t.ticker == "DEAD" and t.delisted and not t.open and t.sell_price == pytest.approx(100 * (1 + DELIST_RETURN))
    assert r.total_return == pytest.approx(DELIST_RETURN)
    assert equal_weight_hold(m).total_return == pytest.approx(-0.5)  # one name at -100%, the other flat


def test_short_gap_is_not_a_delisting():
    from app.backtest.portfolio import Market, Stock
    d0 = date(2024, 1, 1)
    days = [(d0 + timedelta(days=i), 100.0, 100.0) for i in range(100)]
    gap = Stock("GAP", "Tech", days[:90], [(d0, 100.0, 100.0, 100.0)])  # last bar 10 days before the end
    assert Market([gap, Stock("X", "Tech", days, [(d0, 100.0, 100.0, 100.0)])]).delisted == {}


def test_sweep_reports_how_many_settings_were_tried():
    from app.api.portfolio_backtest import SweepOut
    from app.services.portfolio_backtest import SWEEP_SIZE
    assert SWEEP_SIZE == 96
    o = SweepOut(years=5, split=TODAY, benchmark_return=0, benchmark_first=0, benchmark_last=0, rows=[])
    assert o.settings_tested == 96 and o.expected_both_by_chance == 24


# --- sp500_all: every current S&P 500 member, no reliability filter ----------------------------------------------------

class HistSp(Hist):
    """Per-ticker outcomes: REIT/BANK are unsupported models, ODD has only some usable quarters (kept), NOPOINTS has none."""

    def _h(self, t):
        reasons = {"REIT": "model unsupported", "BANK": "model residual_income", "NOPOINTS": "no fiscal year reported in the prior 13 months"}
        if t in reasons:
            return ValueHistory(t, [], reasons[t])
        return ValueHistory(t, POINTS[:2] if t == "ODD" else POINTS, None, "Energy")


SP_MEMBERS = {t: (True, False) for t in ("CHEAP", "FLAT", "ODD", "REIT", "BANK", "NOPOINTS")} | {"NDQ": (False, True)}


def sp_svc():
    return PortfolioBacktestService(HistSp(), Mkt(), universe={"CHEAP": "Tech"}, today=lambda: TODAY, background=False, members=SP_MEMBERS)


def test_sp500_all_is_every_sp500_member_not_the_injected_list_and_unfiltered():
    s = sp_svc()
    u = s.universe_info("sp500_all")
    assert u["size"] == 6 and u["reliability_filter"] is False and "not point-in-time" in u["note"]  # NDQ is not an S&P member; the 1-name test list is ignored
    assert s.scope_sizes("sp500_all")["sp500"] == 6 and "removed_not_reliable_fcff" not in u
    assert s.universe_info("unfiltered")["size"] == 1  # the other modes are unchanged


def test_sp500_all_keeps_partial_names_and_counts_skips_by_reason():
    r = sp_svc().get(None, Policy(slots=2), "all", "sp500_all")
    assert r.used == ["CHEAP", "FLAT", "ODD"]  # ODD has unusable quarters but is kept: no name-level reliability exclusion
    u = r.universe
    assert (u["requested"], u["built"], u["pending"]) == (6, 3, 0)
    assert sum(u["skipped_by_reason"].values()) == 3 and len(u["skipped_by_reason"]) == 3
    assert any("REIT or insurer" in k for k in u["skipped_by_reason"]) and any("bank/broker" in k for k in u["skipped_by_reason"])
    assert r.sectors["ODD"] == "Energy" and r.sectors["CHEAP"] == "Tech"  # a known sector wins; otherwise the history's own
    assert r.missing[1] == 503  # survivorship note exists for the mode


def test_sp500_all_param_accepted_by_both_endpoints():
    from fastapi.testclient import TestClient

    from app.container import build_container, get_container
    from app.main import app
    from app.services.ic_backtest import IcBacktestService

    c = build_container()
    c.portfolio = sp_svc()
    c.ic = IcBacktestService(c.portfolio)
    app.dependency_overrides[get_container] = lambda: c
    try:
        cl = TestClient(app)
        r = cl.get("/api/portfolio-backtest?universe=sp500_all&slots=2").json()
        assert r["universe"]["mode"] == "sp500_all" and r["universe"]["built"] == 3 and "sp500_all" in r["method"]
        assert cl.get("/api/portfolio/today?universe=sp500_all&slots=2").json()["scopes"] == r["scopes"]  # the Today tab honours the company list too
        ic = cl.get("/api/ic-backtest?universe=sp500_all")
        assert ic.status_code == 200 and ic.json()["universe"]["mode"] == "sp500_all"
        assert cl.get("/api/portfolio-backtest?universe=bogus").status_code == 422
    finally:
        app.dependency_overrides.pop(get_container, None)
