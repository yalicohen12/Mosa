from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.data.errors import EdgarUnavailable
from app.data.models import Bar, PriceHistory
from app.main import app
from tests.engine.test_defaults import company
from tests.fakes import FakeMarketData, injected

client = TestClient(app)
F = company(0.06, 0.2)


@pytest.fixture
def market():
    bars = [Bar(date=date.fromordinal(date(2021, 1, 1).toordinal() + i), open=50, high=50, low=50, close=50, adj_close=50, volume=1)
            for i in range(1500)]
    px = PriceHistory(ticker="T", bars=bars, last_price=60.0, last_date=bars[-1].date, sector="Tech", industry="Software")
    m = FakeMarketData(lambda t: F, lambda t: px)
    with injected(app, m) as c:
        m.container = c
        yield m


def test_payload_has_data_version(market):
    dv = client.get("/api/companies/T").json()["data_version"]
    assert dv["latest_filing"]["form"] in ("10-K", "10-Q") and dv["latest_filing"]["filed"]
    assert dv["prices_as_of"] and dv["fundamentals_as_of"] and isinstance(dv["normalizer"], int)


def test_refresh_rebuilds_and_evicts_both_caches(market):
    client.get("/api/companies/T")
    rel = market.container.relative
    rel._cache.get("T", lambda: {"stale": True})
    r = client.post("/api/companies/T/refresh")
    assert r.status_code == 200 and r.json()["status"] == "ready" and "data_version" in r.json()
    assert market.refreshed == ["T"] and "T" not in rel._cache


def test_refresh_cooldown_is_429_per_ticker(market):
    assert client.post("/api/companies/T/refresh").status_code == 200
    r = client.post("/api/companies/T/refresh")
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1


def test_refresh_upstream_down_keeps_cached_context(market):
    client.get("/api/companies/T")

    def down(t):
        raise EdgarUnavailable("down")
    market.refresh = down  # type: ignore[method-assign]
    assert client.post("/api/companies/T/refresh").status_code == 503
    assert client.get("/api/companies/T").status_code == 200
