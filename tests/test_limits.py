import pytest
from fastapi.testclient import TestClient

from app.api import limits
from app.core.ratelimit import KeyedLimiter, TokenBucket
from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.mark.parametrize("bad", ["1ABC", "AAPL;DROP", "TOOLONGTICKER", "A$"])
def test_invalid_ticker_rejected_before_data_layer(client, monkeypatch, bad):
    from app.data import edgar
    monkeypatch.setattr(edgar, "resolve_ticker", lambda t: pytest.fail("data layer touched"))
    assert client.get(f"/api/companies/{bad}").status_code == 422
    assert client.post(f"/api/companies/{bad}/valuation", json={}).status_code == 422


def test_dotted_and_dashed_tickers_are_valid():
    from pydantic import TypeAdapter

    from app.api.params import TickerItem
    ta = TypeAdapter(TickerItem)
    for ok in ["BRK.B", "BRK-B", "googl", "A"]:
        assert ta.validate_python(ok) == ok


def test_peers_list_over_15_is_422(client):
    r = client.put("/api/companies/AAPL/peers", json={"tickers": [f"T{i}" for i in range(16)]})
    assert r.status_code == 422
    r = client.put("/api/companies/AAPL/peers", json={"tickers": ["MSFT", "bad ticker"]})
    assert r.status_code == 422


def test_body_over_64kb_is_413(client):
    r = client.post("/api/companies/AAPL/valuation", content=b"x" * (limits.MAX_BODY_BYTES + 1),
                    headers={"content-type": "application/json"})
    assert r.status_code == 413 and r.json()["code"] == "payload_too_large"


def test_mc_seed_bounds(client):
    r = client.post("/api/companies/AAPL/montecarlo", json={"assumptions": {}, "seed": -1})
    assert r.status_code == 422


def test_compute_rate_limit_returns_429_with_retry_after(client, monkeypatch):
    monkeypatch.setattr(limits, "COMPUTE", KeyedLimiter("compute-test", rate=1, burst=2))
    codes = [client.post("/api/companies/AAPL/sensitivity", json={}).status_code for _ in range(3)]
    assert codes[:2] == [422, 422]  # within budget: reaches validation
    r = client.post("/api/companies/AAPL/sensitivity", json={})
    assert r.status_code == 429 and r.json()["code"] == "rate_limited" and r.json()["retryable"] is True
    assert int(r.headers["Retry-After"]) >= 1


def test_normal_slider_pace_never_limited():
    t = {"now": 0.0}
    lim = KeyedLimiter("pace", rate=20, burst=40, clock=lambda: t["now"])
    for i in range(600):  # 30 s of dragging: valuation + sensitivity every 100 ms
        t["now"] = i * 0.1
        assert lim.check("127.0.0.1") == 0 and lim.check("127.0.0.1") == 0


def test_keyed_limiter_is_bounded():
    lim = KeyedLimiter("bounded", rate=1, burst=1, max_keys=3)
    for k in "abcde":
        lim.check(k)
    assert len(lim._buckets) == 3


def test_try_acquire_does_not_consume_when_empty():
    t = {"now": 0.0}
    b = TokenBucket("t-try", rate=1, burst=1, clock=lambda: t["now"])
    assert b.try_acquire() == 0
    assert b.try_acquire() == pytest.approx(1.0)
    t["now"] = 1.0
    assert b.try_acquire() == 0


def test_new_company_burst_is_capped(monkeypatch):
    from app.core.errors import RateLimited
    from app.services.company_context import CompanyContextService
    svc = CompanyContextService(market=None)  # type: ignore[arg-type]
    monkeypatch.setattr(svc, "_load", lambda t: object())
    svc._new_companies = TokenBucket("nc-test", rate=0.001, burst=3)
    for t in ["A", "B", "C"]:
        svc.get(t)
    svc.get("A")  # cached: never limited
    with pytest.raises(RateLimited):
        svc.get("D")
