from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.container import build_container, get_container
from app.data.errors import TickerNotFound
from app.data.models import Bar, PriceHistory
from app.main import app
from app.services.value_backtest import ValueBacktestService
from app.services.value_history import ValueHistory, ValuePoint

START = date(2024, 1, 1)


class History:
    def __init__(self, points=True):
        self.points = points

    def get(self, ticker):
        if ticker == "NOPE":
            raise TickerNotFound(ticker)
        if not self.points:
            return ValueHistory(ticker, [], "model residual_income")
        return ValueHistory(ticker, [ValuePoint(START, 100.0, 80.0, 100.0, 120.0, 100.0)])


class Market:
    def prices(self, ticker):
        closes = [100, 75, 70, 90, 125, 130]
        bars = [Bar(date=START + timedelta(days=i), open=c, high=c, low=c, close=c, adj_close=c, volume=1) for i, c in enumerate(closes)]
        return PriceHistory(ticker=ticker, bars=bars, last_price=130, last_date=bars[-1].date)


def svc(points=True):
    return ValueBacktestService(History(points), Market())


def test_grid_benchmark_and_selected():
    r = svc().get("AAPL", 0.2, 0.2)
    assert len(r.grid) == 16 and r.reason is None
    assert r.selected.total_return > 0 and r.selected.trades[0].buy_price == 75
    assert abs(r.benchmark.total_return - 0.3) < 1e-9
    assert len(r.walk) == 6 and r.walk[0] == (START, 100.0, 100.0)


def test_no_points_reports_why():
    r = svc(points=False).get("JPM", 0.2, 0.2)
    assert r.reason == "model residual_income" and r.grid == [] and r.selected is None and r.benchmark is None


def test_endpoint_shape_and_errors():
    c = build_container()
    c.backtest = svc()
    app.dependency_overrides[get_container] = lambda: c
    try:
        client = TestClient(app)
        r = client.get("/api/companies/AAPL/value-backtest?buy_below=0.2&sell_above=0.2").json()
        assert len(r["grid"]) == 16 and r["selected"]["trades"][0]["buy_price"] == 75 and "in-sample" in r["method"]
        assert client.get("/api/companies/AAPL/value-backtest").status_code == 200  # defaults 0.2 / 0.2
        assert client.get("/api/companies/AAPL/value-backtest?buy_below=2").status_code == 422
        assert client.get("/api/companies/NOPE/value-backtest").status_code == 404
    finally:
        app.dependency_overrides.pop(get_container, None)
