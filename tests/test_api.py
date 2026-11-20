from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.data.models import Bar, PriceHistory
from app.main import app
from tests.engine.test_defaults import company

client = TestClient(app)


@pytest.fixture(autouse=True)
def fake_data(monkeypatch):
    routes._ctx.clear()
    f = company(0.06, 0.2)
    bars = [Bar(date=date(2021, 1, 1).fromordinal(date(2021, 1, 1).toordinal() + i), open=50, high=50, low=50, close=50 + i * 0.01, adj_close=50, volume=1)
            for i in range(1500)]
    px = PriceHistory(ticker="T", bars=bars, last_price=60.0, last_date=bars[-1].date, sector="Tech", industry="Software")
    monkeypatch.setattr(routes.service, "get_fundamentals", lambda t: f if t != "NOPE" else (_ for _ in ()).throw(routes.TickerNotFound("NOPE")))
    monkeypatch.setattr(routes.prices, "get_prices", lambda t: px)
    monkeypatch.setattr(routes.macro_mod, "get_macro", lambda: (_ for _ in ()).throw(routes.DataError("x")))
    monkeypatch.setattr(routes.beta_mod, "compute_beta", lambda t: (_ for _ in ()).throw(routes.InsufficientHistory("x")))


def test_company_valuation_sensitivity_flow():
    c = client.get("/api/companies/T").json()
    assert c["status"] == "ready" and set(c["scenario_values"]) == {"bear", "base", "bull", "blended"}
    assert len(c["history"]) == 6 and c["limits"]["terminal_growth"] == [-0.02, 0.06]
    a = c["default_assumptions"]["base"]
    r = client.post("/api/companies/T/valuation", json={"assumptions": a})
    assert r.status_code == 200
    v = r.json()
    assert v["value_per_share"] == pytest.approx(c["scenario_values"]["base"]) and len(v["forecast"]) == 10 and v["reverse"]
    assert client.post("/api/companies/T/valuation?reverse=false", json={"assumptions": a}).json()["reverse"] is None
    s = client.post("/api/companies/T/sensitivity", json={"assumptions": a}).json()
    assert len(s["values"]) == 7 and len(s["values"][0]) == 9 and s["base_cell"] == [3, 4]


def test_validation_and_errors():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    bad = {**a, "wacc_override": 0.03, "terminal_growth": 0.03}
    r = client.post("/api/companies/T/valuation", json={"assumptions": bad})
    assert r.status_code == 422 and "WACC must exceed" in r.text
    assert client.get("/api/companies/NOPE").status_code == 404


def test_montecarlo_endpoints():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    cfg = client.post("/api/companies/T/montecarlo/defaults", json={"assumptions": a}).json()
    assert {v["name"] for v in cfg["variables"]} >= {"revenue_growth_y1", "wacc"}
    r = client.post("/api/companies/T/montecarlo", json={"assumptions": a, "n": 2000, "seed": 1})
    assert r.status_code == 200
    m = r.json()
    assert set(m["percentiles"]) == {"p5", "p10", "p25", "p50", "p75", "p90", "p95"} and len(m["histogram"]["counts"]) == 40
    assert client.post("/api/companies/T/montecarlo", json={"assumptions": a, "config": cfg, "n": 2000}).status_code == 200
    bad = {**cfg, "correlations": [{"a": "wacc", "b": "terminal_growth", "rho": 0.9}, {"a": "wacc", "b": "revenue_growth_y1", "rho": 0.9},
                                   {"a": "terminal_growth", "b": "revenue_growth_y1", "rho": -0.9}]}
    assert client.post("/api/companies/T/montecarlo", json={"assumptions": a, "config": bad, "n": 1000}).status_code == 422
    assert client.post("/api/companies/T/montecarlo", json={"assumptions": a, "n": 10}).status_code == 422  # n >= 500
