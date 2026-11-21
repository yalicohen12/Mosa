from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.api import relative as rapi
from app.data import peers, prices, service
from app.data.errors import EdgarUnavailable, TickerNotFound
from app.data.models import Bar, FinPeriod, Financials, PriceHistory
from app.main import app
from tests.engine.test_defaults import company
from tests.fakes import FakeMarketData, injected

client = TestClient(app)


@pytest.fixture(autouse=True)
def fake_data(monkeypatch):
    rapi._cache.clear(); peers._row_cache.clear()
    f = company(0.06, 0.2)
    kinds = {"T": "fcff", **{k: "residual_income" for k in ("FIN", "FIN2", "FIN3", "FIN4")}}

    def fund(t):
        if t == "NOPE":
            raise TickerNotFound(t)
        fin = Financials(annual=[FinPeriod(label=f"FY{y}", fiscal_year=y, equity_common=1e10, tangible_equity=8e9, net_income_common=1.2e9, diluted_shares=1e8,
                                           dividends_common=3e8) for y in (2022, 2023, 2024)]) if kinds.get(t) == "residual_income" else None
        return f.model_copy(update={"sector_model": kinds.get(t, "fcff"), "ticker": t, "financials": fin})

    def px(t):
        n = 1500
        bars = [Bar(date=date.fromordinal(date(2021, 1, 1).toordinal() + i), open=50, high=70, low=40, close=50 + i * 0.01, adj_close=50, volume=1) for i in range(n)]
        return PriceHistory(ticker=t, bars=bars, last_price=60.0 + (ord(t[0]) % 5), last_date=bars[-1].date, sector="Tech", industry="Software")

    # relative and peer scoring still read app.data directly; they move behind repositories in the next #40 step
    monkeypatch.setattr(service, "get_fundamentals", fund)
    monkeypatch.setattr(prices, "get_prices", px)
    monkeypatch.setattr(peers, "candidates", lambda t: ["A", "B", "C", "D", "FIN", "NOPE"])
    market = FakeMarketData(fund, px)
    with injected(app, market):
        yield market


def test_relative_default_peers():
    r = client.get("/api/companies/T/relative").json()
    assert r["status"] == "ready" and r["peers"]["source"] == "default"
    assert sorted(x["ticker"] for x in r["peers"]["rows"]) == ["A", "B", "C", "D"]  # default peers are size-ranked, so order varies
    assert {s["ticker"] for s in r["peers"]["skipped"]} == {"FIN", "NOPE"}
    assert r["peers"]["stats"]["pe"]["n"] == 4 and r["multiples"]["pe"] > 0
    kinds = {b["kind"] for b in r["football_field"]["bars"]}
    assert {"dcf", "peer", "range52w", "blend"} <= kinds
    assert r["blended"]["dcf_weight"] == 0.5
    mid = r["blended"]["mid"]
    assert mid == pytest.approx(0.5 * r["dcf"]["mid"] + 0.5 * r["relative_value"]["mid"])
    r1 = client.get("/api/companies/T/relative?dcf_weight=1").json()
    assert r1["blended"]["mid"] == pytest.approx(r1["dcf"]["mid"])
    assert client.get("/api/companies/T/relative?dcf_weight=2").status_code == 422


def test_missing():
    assert client.get("/api/companies/NOPE/relative").status_code == 404


def test_financials_relative(monkeypatch):
    monkeypatch.setattr(peers, "candidates", lambda t: ["A", "FIN2", "FIN3", "FIN4", "NOPE"])
    r = client.get("/api/companies/FIN/relative").json()
    assert r["status"] == "ready"
    # price 60; EPS = 1.2e9/1e8 = 12, book 1e10/1e8 = 100, tangible 80
    assert r["metrics"] == pytest.approx({"pe": 12, "pb": 100, "ptbv": 80})
    assert r["multiples"] == pytest.approx({"pe": 5, "pb": 0.6, "ptbv": 0.75})
    assert sorted(x["ticker"] for x in r["peers"]["rows"]) == ["FIN2", "FIN3", "FIN4"]  # fcff peers rejected
    assert {s["ticker"] for s in r["peers"]["skipped"]} == {"A", "NOPE"}
    assert set(r["peers"]["stats"]) == {"pe", "pb", "ptbv"} and r["peers"]["stats"]["ptbv"]["median"] == pytest.approx(0.75)
    assert set(r["history"]["stats"]) == {"pe", "pb", "ptbv"} and "ptbv" in r["history"]["series"][0]
    imp = r["implied"]["peers"]
    assert imp["pe"]["mid"] == pytest.approx(60) and imp["ptbv"]["mid"] == pytest.approx(60) and imp["pb"]["mid"] == pytest.approx(60)
    assert r["relative_value"]["basis"] == ["pe", "ptbv"]
    bars = {b["label"]: b for b in r["football_field"]["bars"]}
    assert {"P/E (peers)", "P/B (peers)", "P/TBV (peers)", "52-week range", "Blended value"} <= set(bars)
    assert bars["Residual income (bear-bull)"]["kind"] == "dcf" and not any("EV/" in k for k in bars)
    assert r["blended"]["mid"] == pytest.approx(0.5 * r["dcf"]["mid"] + 0.5 * r["relative_value"]["mid"])
    assert client.get("/api/companies/FIN/relative?dcf_weight=1").json()["blended"]["mid"] == pytest.approx(r["dcf"]["mid"])


def test_fcff_default_peers_exclude_financials():
    r = client.get("/api/companies/T/relative").json()
    assert "ptbv" not in r["peers"]["stats"] and "FIN" not in [x["ticker"] for x in r["peers"]["rows"]]


def test_peer_override_roundtrip():
    assert client.put("/api/companies/T/peers", json={"tickers": ["b", "c", "T", "B", "d"]}).json() == {"source": "custom", "override": ["B", "C", "D"]}
    g = client.get("/api/companies/T/peers").json()
    assert g["source"] == "custom" and g["tickers"] == ["B", "C", "D"]
    assert [x["ticker"] for x in client.get("/api/companies/T/relative").json()["peers"]["rows"]] == ["B", "C", "D"]
    assert client.put("/api/companies/T/peers", json={"tickers": ["bad ticker"]}).status_code == 422
    assert client.put("/api/companies/T/peers", json={"tickers": None}).json()["source"] == "default"


def test_peers_hardening(monkeypatch):
    assert client.put("/api/companies/NOPE/peers", json={"tickers": ["A"]}).status_code == 404
    assert peers.get_override("NOPE") is None  # nothing written for an unknown ticker
    assert client.put("/api/companies/T/peers", json={"tickers": [f"X{i}" for i in range(51)]}).status_code == 422
    monkeypatch.setattr(peers, "resolve", lambda *a: (_ for _ in ()).throw(EdgarUnavailable("down")))
    assert client.get("/api/companies/T/peers").status_code == 503


def test_search_limits_and_host_allowlist(fake_data):
    fake_data.ticker_rows = [{"ticker": f"A{i}", "name": "Acme"} for i in range(100)]
    assert len(client.get("/api/tickers/search?q=a").json()) == 10
    for bad in ("limit=-1", "limit=0", "limit=51"):
        assert client.get(f"/api/tickers/search?q=a&{bad}").status_code == 422
    assert client.get("/api/tickers/search?q=" + "a" * 41).status_code == 422
    assert client.get("/api/health", headers={"host": "evil.example"}).status_code == 400
    assert client.get("/api/health", headers={"host": "localhost:8000"}).status_code == 200
