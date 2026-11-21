from fastapi.testclient import TestClient

import pytest

from app.api import relative as rapi
from app.data import errors as de
from app.main import app
from tests.fakes import FakeMarketData, injected

client = TestClient(app, raise_server_exceptions=False)


@pytest.fixture(autouse=True)
def market():
    m = FakeMarketData(lambda t: (_ for _ in ()).throw(de.TickerNotFound(t)), lambda t: (_ for _ in ()).throw(de.PriceUnavailable(t)))
    rapi._cache.clear()
    with injected(app, m):
        yield m


def _fail(market, exc):
    def boom(t):
        raise exc
    market.set_fundamentals(boom)


def test_not_found_has_code_and_keeps_string_detail(market):
    _fail(market, de.TickerNotFound("ZZZZ"))
    r = client.get("/api/companies/ZZZZ")
    b = r.json()
    assert r.status_code == 404 and b["code"] == "ticker_not_found" and b["retryable"] is False
    assert isinstance(b["detail"], str) and b["detail"].startswith("ticker_not_found")  # old clients read detail


def test_upstream_outage_is_retryable_503(market):
    _fail(market, de.EdgarUnavailable("SEC down"))
    r = client.get("/api/companies/AAPL")
    assert r.status_code == 503 and r.json()["code"] == "edgar_unavailable" and r.json()["retryable"] is True


def test_invalid_data_value_error(market):
    _fail(market, ValueError("no revenue"))
    b = client.get("/api/companies/AAPL").json()
    assert b["code"] == "invalid_data" and b["message"] == "no revenue"


def test_validation_error_keeps_pydantic_list():
    r = client.get("/api/tickers/search?q=a&limit=0")
    b = r.json()
    assert r.status_code == 422 and b["code"] == "validation_error" and isinstance(b["detail"], list) and b["detail"][0]["loc"]


def test_unknown_route_and_unhandled_error(market):
    assert client.get("/api/nope").json()["code"] == "not_found"
    _fail(market, RuntimeError("bug"))
    r = client.get("/api/companies/AAPL")
    assert r.status_code == 500 and r.json() == {"detail": "Internal Server Error", "code": "internal", "message": "Internal Server Error", "retryable": True}
