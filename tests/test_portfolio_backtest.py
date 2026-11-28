from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.backtest.portfolio import Policy
from app.services.portfolio_backtest import PortfolioBacktestService
from app.services.value_history import ValueHistory, ValuePoint

TODAY = date(2026, 11, 21)
START = TODAY - timedelta(days=400)


class Hist:
    """Value 100 always (bear 80, bull 120); an unknown ticker has no points."""

    def __init__(self, ready=None):
        self.ready, self.gets = ready if ready is not None else set(), []

    def peek(self, t, years=5):
        return self._h(t) if t in self.ready else None

    def get(self, t, years=5):
        self.gets.append(t)
        self.ready.add(t)
        return self._h(t)

    def _h(self, t):
        if t == "NOVAL":
            return ValueHistory(t, [], "model residual_income")
        return ValueHistory(t, [ValuePoint(START, 100, 80, 100, 120, 100)])


class Mkt:
    def prices(self, t):
        closes = [100 + (i % 2) * 0 if t != "CHEAP" else (70 if i < 200 else 100) for i in range(400)]
        bars = [SimpleNamespace(date=START + timedelta(days=i), close=c, adj_close=c) for i, c in enumerate(closes)]
        return SimpleNamespace(bars=bars)


def svc(ready=None):
    s = PortfolioBacktestService(Hist(ready), Mkt(), universe={"CHEAP": "Tech", "FLAT": "Tech", "NOVAL": "Fin"}, today=lambda: TODAY, background=False)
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


def test_optimise_returns_a_grid_and_a_held_out_test():
    o = svc().optimise(["CHEAP", "FLAT"], Policy(slots=2), years=1)
    assert len(o.cells) == 16 and o.best in o.cells
    assert o.train_best is not None and o.test.portfolio is not None and o.split < TODAY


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
        o = cl.get("/api/portfolio-backtest/optimise?years=1&tickers=CHEAP,FLAT&slots=2").json()
        assert len(o["cells"]) == 16 and o["test"]["portfolio"]["equity"] and "split" in o
        assert cl.get("/api/portfolio-backtest?buy_below=2").status_code == 422
    finally:
        app.dependency_overrides.pop(get_container, None)
