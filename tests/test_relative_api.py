from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.api import relative as rapi, routes
from app.data import peers
from app.data.models import Bar, FinPeriod, Financials, PriceHistory
from app.main import app
from tests.engine.test_defaults import company

client = TestClient(app)


@pytest.fixture(autouse=True)
def fake_data(monkeypatch):
    routes._ctx.clear(); rapi._cache.clear(); peers._row_cache.clear()
    f = company(0.06, 0.2)
    kinds = {"T": "fcff", "FIN": "residual_income"}

    def fund(t):
        if t == "NOPE":
            raise routes.TickerNotFound(t)
        fin = Financials(annual=[FinPeriod(label=f"FY{y}", fiscal_year=y, equity_common=1e10, tangible_equity=8e9, net_income_common=1.2e9, diluted_shares=1e8,
                                           dividends_common=3e8) for y in (2022, 2023, 2024)]) if kinds.get(t) == "residual_income" else None
        return f.model_copy(update={"sector_model": kinds.get(t, "fcff"), "ticker": t, "financials": fin})

    def px(t):
        n = 1500
        bars = [Bar(date=date.fromordinal(date(2021, 1, 1).toordinal() + i), open=50, high=70, low=40, close=50 + i * 0.01, adj_close=50, volume=1) for i in range(n)]
        return PriceHistory(ticker=t, bars=bars, last_price=60.0 + (ord(t[0]) % 5), last_date=bars[-1].date, sector="Tech", industry="Software")

    monkeypatch.setattr(routes.service, "get_fundamentals", fund)
    monkeypatch.setattr(routes.prices, "get_prices", px)
    monkeypatch.setattr(routes.macro_mod, "get_macro", lambda: (_ for _ in ()).throw(routes.DataError("x")))
    monkeypatch.setattr(routes.beta_mod, "compute_beta", lambda t: (_ for _ in ()).throw(routes.InsufficientHistory("x")))
    monkeypatch.setattr(peers, "candidates", lambda t: ["A", "B", "C", "D", "FIN", "NOPE"])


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


def test_unsupported_and_missing():
    r = client.get("/api/companies/FIN/relative").json()
    assert r["status"] == "unsupported" and r["reason"]
    assert client.get("/api/companies/NOPE/relative").status_code == 404


def test_peer_override_roundtrip():
    assert client.put("/api/companies/T/peers", json={"tickers": ["b", "c", "T", "B", "d"]}).json() == {"source": "custom", "override": ["B", "C", "D"]}
    g = client.get("/api/companies/T/peers").json()
    assert g["source"] == "custom" and g["tickers"] == ["B", "C", "D"]
    assert [x["ticker"] for x in client.get("/api/companies/T/relative").json()["peers"]["rows"]] == ["B", "C", "D"]
    assert client.put("/api/companies/T/peers", json={"tickers": ["bad ticker"]}).status_code == 422
    assert client.put("/api/companies/T/peers", json={"tickers": None}).json()["source"] == "default"
