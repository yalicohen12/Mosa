"""Signal quality: rank IC, Newey-West, quantile spread and error-correction slope on synthetic panels with known answers."""
import math
import random
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.backtest import ic
from app.backtest.pit import PriceSeries
from app.services.ic_backtest import IcBacktestService, analyse
from app.services.portfolio_backtest import PortfolioBacktestService
from app.services.value_history import ValueHistory, ValuePoint


def quarter_ends(n, start=date(2016, 12, 31)):
    return [ic.add_months(start, 3 * i) for i in range(n)]


def panel(n_dates=12, n_names=20, ret=lambda g, rng: g, seed=1, months=(3,), sector=lambda i: "A" if i % 2 else "B"):
    """Each date, each name has its own gap; its forward return is ret(gap)."""
    rng = random.Random(seed)
    return [ic.Obs(f"T{i}", d, sector(i), g, {m: ret(g, rng) for m in months})
            for d in quarter_ends(n_dates) for i in range(n_names) for g in [rng.gauss(0, 0.3)]]


def test_add_months_clamps_month_end():
    assert ic.add_months(date(2020, 11, 30), 3) == date(2021, 2, 28)
    assert ic.add_months(date(2020, 12, 31), 12) == date(2021, 12, 31)


def test_forward_returns_skip_holes_and_use_next_trading_day():
    d0 = date(2020, 1, 1)
    dates = [d0 + timedelta(days=i) for i in range(0, 400) if i not in range(88, 95)]  # a week-long hole near 3 months
    adj = [100.0 * math.exp(0.001 * i) for i in range(len(dates))]
    f = ic.forward_returns(dates, adj, d0, horizons=(3, 12, 36))
    assert 12 in f and 36 not in f  # 36m is past the data
    assert 3 not in f or abs(f[3]) < 1  # whichever way the hole falls, no guessed price
    assert ic.forward_returns(dates, adj, date(2019, 1, 1)) == {}


def test_perfect_signal_gives_ic_one_and_noise_gives_about_zero():
    perfect = panel(ret=lambda g, r: 2 * g + 0.1)
    assert all(c == pytest.approx(1.0) for _, c, _ in ic.ic_series(perfect, 3))
    noise = panel(n_dates=60, n_names=40, ret=lambda g, r: r.gauss(0, 0.2))
    x = [c for _, c, _ in ic.ic_series(noise, 3)]
    assert abs(sum(x) / len(x)) < 0.05
    assert abs(ic.summarize(x, 3).t_nw) < 3


def test_too_few_names_gives_no_ic():
    assert ic.ic_series(panel(n_names=ic.MIN_NAMES - 1), 3) == []


def test_sector_neutral_ignores_sector_level_differences():
    # gap and return both carry a big sector offset but are unrelated inside a sector
    def p(seed):
        rng = random.Random(seed)
        out = []
        for d in quarter_ends(30):
            for i in range(20):
                off = 1.0 if i % 2 else -1.0
                out.append(ic.Obs(f"T{i}", d, "A" if i % 2 else "B", off + rng.gauss(0, .1), {3: off + rng.gauss(0, .1)}))
        return out
    pp = p(3)
    raw = [c for _, c, _ in ic.ic_series(pp, 3)]
    sn = [c for _, c, _ in ic.ic_series(pp, 3, sector_neutral=True)]
    assert sum(raw) / len(raw) > 0.5 and abs(sum(sn) / len(sn)) < 0.15


def test_spearman_ties_and_constant():
    assert ic.spearman([1, 1, 2, 3], [1, 2, 3, 4]) == pytest.approx(0.9486832980505138)
    assert ic.spearman([1, 1, 1, 1], [1, 2, 3, 4]) is None


def test_newey_west_t_is_smaller_than_naive_under_positive_autocorrelation():
    rng = random.Random(7)
    x, e = [], 0.0
    for _ in range(80):  # AR(1) with positive persistence: overlapping windows look like this
        e = 0.8 * e + rng.gauss(0, 0.1)
        x.append(0.02 + e)
    assert ic.newey_west_t(x, 0) == pytest.approx(ic.naive_t(x), rel=0.02)  # lag 0 is the plain t (up to n vs n-1)
    assert abs(ic.newey_west_t(x, 4)) < abs(ic.naive_t(x))


def test_summary_nonoverlap_and_lag():
    assert ic.nw_lag(3) == 0 and ic.nw_lag(12) == 3 and ic.nw_lag(36) == 11
    assert ic.non_overlapping(list(range(12)), 12) == [0, 4, 8]
    s = ic.summarize([0.1, 0.2, -0.1, 0.3], 3)
    assert s.n == 4 and s.hit == 0.75 and s.mean == pytest.approx(0.125)


def test_quantile_spread_is_monotone_for_a_perfect_signal_and_flat_for_noise():
    q = ic.quantile_spread(panel(n_names=40, ret=lambda g, r: g), 3)
    assert q.buckets == 5 and q.means == sorted(q.means) and q.monotonicity == pytest.approx(1.0) and q.spread.mean > 0
    small = ic.quantile_spread(panel(n_names=20, ret=lambda g, r: g), 3)
    assert small.buckets == 3
    flat = ic.quantile_spread(panel(n_dates=60, n_names=40, ret=lambda g, r: r.gauss(0, .2)), 3)
    assert abs(flat.spread.mean) < 0.06


def test_ec_slope_and_half_life():
    gaps = [i / 40 for i in range(40)]
    s = ic.ec_slope(gaps, [0.5 * g for g in gaps], 12)  # half the gap closes in 12 months
    assert s.beta == pytest.approx(0.5) and s.half_life_months == pytest.approx(12)
    assert ic.ec_slope(gaps, [-g for g in gaps], 12).half_life_months is None  # price moved away
    assert ic.ec_slope(gaps, [1.5 * g for g in gaps], 12).half_life_months is None  # beta above 1: no decay model
    assert ic.ec_slope(gaps[:19], gaps[:19], 12) == ic.EcSlope(19, None, None)  # too few points


def _stock(t, sector, i, n=30):
    """Price path where the value is the future price: the gap predicts the next-quarter return exactly."""
    d0 = date(2016, 1, 1)
    days = [d0 + timedelta(days=k) for k in range(0, 365 * 9)]
    rng = random.Random(i)
    adj = [100.0]
    for _ in days[1:]:
        adj.append(adj[-1] * math.exp(rng.gauss(0, 0.01)))
    values = []
    for q in quarter_ends(n):
        k = (q - d0).days
        if 0 <= k < len(days) - 1:
            future = adj[min(k + 91, len(days) - 1)]
            values.append((q, future * .8, future, future * 1.2))  # value is exactly the price one quarter on
    return SimpleNamespace(ticker=t, sector=sector, days=[(d, a, a) for d, a in zip(days, adj)], values=values)


def test_build_panel_and_analyse_end_to_end():
    stocks = [_stock(f"S{i}", "A" if i % 2 else "B", i) for i in range(12)]
    n, first, last, horizons, sectors, rows = analyse(stocks)
    h3 = horizons[0]
    assert h3.months == 3 and h3.raw.mean > 0.9  # the value is the next price, so the gap ranks the 3m return almost perfectly
    assert len(h3.series) == h3.raw.n and n >= h3.raw.n
    assert {s.sector for s in sectors} == {"A", "B"} and len(rows) == 12
    assert all(c.mean_ic is None or c.n_dates >= ic.MIN_SECTOR_DATES for s in sectors for c in s.cells)


def test_service_reports_pending_and_skipped_and_api_shape():
    class Hist:
        def peek(self, t, years=5):
            return None

        def prices(self, t):
            d, c, a = zip(*_stock(t, "A", hash(t) % 97).days)
            return PriceSeries(list(d), list(c), list(a))

        def get(self, t, years=5):
            if t == "NOVAL":
                return ValueHistory(t, [], "model residual_income")
            s = _stock(t, "A", hash(t) % 97)
            return ValueHistory(t, [ValuePoint(a, c, b, c, d, c) for a, b, c, d in s.values])

    class Mkt:
        def prices(self, t):
            s = _stock(t, "A", hash(t) % 97)
            return SimpleNamespace(bars=[SimpleNamespace(date=d, close=c, adj_close=a) for d, c, a in s.days])

    names = [f"S{i}" for i in range(10)]
    uni = {**{t: "Tech" for t in names}, "NOVAL": "Fin"}
    pf = PortfolioBacktestService(Hist(), Mkt(), universe=uni, today=lambda: date(2026, 1, 1), background=False, members={})
    svc = IcBacktestService(pf)
    r = svc.get(None)
    assert r.skipped == {"NOVAL": "model residual_income"} and r.pending == [] and len(r.used) == 10 and r.horizons
    assert len(r.bound) == len(ic.HORIZONS) * 4 and all(b.f == pytest.approx(79 / 267) for b in r.bound) and svc.get(["S1"]).bound == []  # survivorship bound: every horizon x 4 scenarios; none for a hand-picked list

    from fastapi.testclient import TestClient

    from app.container import build_container, get_container
    from app.main import app

    c = build_container()
    c.ic = svc
    app.dependency_overrides[get_container] = lambda: c
    try:
        body = TestClient(app).get("/api/ic-backtest").json()
    finally:
        app.dependency_overrides.clear()
    assert [h["months"] for h in body["horizons"]] == list(ic.HORIZONS)
    assert body["horizons"][0]["raw"]["mean"] > 0.5 and "Survivorship" in body["method"]
    assert body["skipped"] == {"NOVAL": "model residual_income"} and body["stocks"][0]["slopes"][0]["months"] == 3


def test_not_ready_tickers_are_pending():
    class Hist:
        def peek(self, t, years=5):
            return None

    pf = PortfolioBacktestService(Hist(), None, universe={"A": "Tech"}, today=lambda: date(2026, 1, 1), background=True, members={})
    pf._submit = lambda t: pf._queued.add(t)
    r = IcBacktestService(pf).get(["A"])
    assert r.pending == ["A"] and r.used == [] and r.horizons == []


def test_signal_test_uses_the_long_price_history_not_the_ten_year_market_bars():
    """Value rows go back to 2012 and market bars only to 2020: forward returns come from the value history's own prices,
    while the portfolio backtest keeps the market bars."""
    start, asked = date(2012, 1, 1), []
    days = [start + timedelta(days=k) for k in range(365 * 12)]
    price = lambda n, d: 100 * math.exp(n * (d - start).days / 100_000)  # noqa: E731  stock n rises at speed n

    class Hist:
        def get(self, t, years=5):
            asked.append(years)
            n = int(t[1:])
            return ValueHistory(t, [ValuePoint(q, price(n, q), 80, v, 120, v)  # value n% above the price: faster stocks look cheaper
                                    for q in quarter_ends(40, date(2012, 3, 31)) for v in [price(n, q) * math.exp(n / 100)]])

        def prices(self, t):
            px = [price(int(t[1:]), d) for d in days]
            return PriceSeries(days, px, px)

    class Mkt:
        def prices(self, t):
            return SimpleNamespace(bars=[SimpleNamespace(date=d, close=100.0, adj_close=100.0) for d in days if d >= date(2020, 1, 1)])

    names = [f"S{i}" for i in range(10)]
    pf = PortfolioBacktestService(Hist(), Mkt(), universe={t: "Tech" for t in names}, today=lambda: date(2024, 1, 1), background=False, members={})
    r = IcBacktestService(pf).get(None)
    assert set(asked) == {15}  # fifteen years of values are requested
    assert r.first == date(2012, 3, 31) and r.horizons[0].raw.mean == pytest.approx(1.0)
    assert pf._stocks["S1"].days[0][0] == date(2020, 1, 1)
