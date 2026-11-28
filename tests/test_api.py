from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.data.errors import NoFinancials, TickerNotFound
from app.data.models import Bar, PriceHistory
from app.main import app
from app.services.company_context import reliability
from tests.engine.test_defaults import company
from tests.fakes import FakeMarketData, injected

client = TestClient(app)


F = company(0.06, 0.2)


def _fund(t: str):
    if t == "NOPE":
        raise TickerNotFound("NOPE")
    return F


@pytest.fixture(autouse=True)
def fake_data():
    bars = [Bar(date=date(2021, 1, 1).fromordinal(date(2021, 1, 1).toordinal() + i), open=50, high=50, low=50, close=50 + i * 0.01, adj_close=50, volume=1)
            for i in range(1500)]
    px = PriceHistory(ticker="T", bars=bars, last_price=60.0, last_date=bars[-1].date, sector="Tech", industry="Software")
    market = FakeMarketData(_fund, lambda t: px)
    with injected(app, market):
        yield market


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


def test_patch_endpoint_values_before_and_after():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    body = {"assumptions": a, "patch": {"label": "lower margin", "source": "agent",
                                        "ops": [{"field": "ebit_margin_target", "op": "add", "value": -0.05}]}}
    r = client.post("/api/companies/T/patch", json=body)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["assumptions"]["ebit_margin_target"] == pytest.approx(a["ebit_margin_target"] - 0.05)
    assert d["delta"] < 0 and d["value_after"] == pytest.approx(d["result"]["value_per_share"])
    assert [c["field"] for c in d["changes"]] == ["ebit_margin_target"] and d["result"]["reverse"] is None
    bad = {"assumptions": a, "patch": {"label": "x", "ops": [{"field": "terminal_growth", "op": "set", "value": 0.06}]}}
    r = client.post("/api/companies/T/patch", json=bad)
    assert r.status_code == 422 and r.json()["code"] == "invalid_patch"
    r = client.post("/api/companies/T/patch", json={"assumptions": a, "patch": {"label": "x", "ops": [{"field": "nope", "op": "set", "value": 1}]}})
    assert r.status_code == 422


def test_stress_endpoint_runs_every_template():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    r = client.post("/api/companies/T/stress", json={"assumptions": a})
    assert r.status_code == 200, r.text
    d = r.json()
    assert [x["plan"]["template"] for x in d["results"]] == ["gfc_2008", "rates_2022", "covid_2020"]
    for x in d["results"]:
        assert x["value"] <= d["base_value"] + 1e-9 and x["plan"]["sources"] and 0 <= x["prob_above_price"] <= 1
    one = client.post("/api/companies/T/stress", json={"assumptions": a, "templates": ["rates_2022"]}).json()
    assert len(one["results"]) == 1 and one["results"][0]["plan"]["basis"] == "market_only"


def test_quality_endpoint():
    r = client.get("/api/companies/T/quality")
    assert r.status_code == 200, r.text
    d = r.json()
    assert {d["altman"]["name"], d["beneish"]["name"], d["piotroski"]["name"]} == {"Altman", "Beneish", "Piotroski"}
    assert len(d["beneish"]["components"]) == 8 and len(d["piotroski"]["components"]) == 9 and d["fiscal_year"]


def test_validation_and_errors():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    bad = {**a, "wacc_override": 0.03, "terminal_growth": 0.03}
    r = client.post("/api/companies/T/valuation", json={"assumptions": bad})
    assert r.status_code == 422 and "WACC must exceed" in r.text
    assert client.get("/api/companies/NOPE").status_code == 404


def test_growth_path_elements_are_bounded():
    c = client.get("/api/companies/T").json()
    a, (lo, hi) = c["default_assumptions"]["base"], c["limits"]["growth_path"]
    n = a["horizon_years"]
    ok = client.post("/api/companies/T/valuation?reverse=false", json={"assumptions": {**a, "growth_path": [lo] + [hi] * (n - 1)}})
    assert ok.status_code == 200
    r = client.post("/api/companies/T/valuation", json={"assumptions": {**a, "growth_path": [0.05] * (n - 1) + [-1.5]}})
    assert r.status_code == 422
    assert any("growth_path" in d["loc"] for d in r.json()["detail"])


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


def test_montecarlo_scenario_mixture_round_trips_weights():
    sc = client.get("/api/companies/T").json()["default_assumptions"]
    w = {"bear": 0.3, "base": 0.4, "bull": 0.3}
    r = client.post("/api/companies/T/montecarlo", json={"assumptions": sc["base"], "n": 2000, "seed": 1, "mixture": {"scenarios": sc, "weights": w}})
    assert r.status_code == 200
    mx = r.json()["mixture"]
    assert mx["weights"] == w and sum(mx["counts"].values()) == 2000
    bad = {"bear": 0.5, "base": 0.5, "bull": 0.5}
    assert client.post("/api/companies/T/montecarlo", json={"assumptions": sc["base"], "mixture": {"scenarios": sc, "weights": bad}}).status_code == 422


def test_foreign_filer_is_unsupported_not_error(fake_data):
    def nofin(t):
        raise NoFinancials("TSM: no us-gaap facts")
    fake_data.set_fundamentals(nofin)
    fake_data.names["TSM"] = "Taiwan Semi"
    r = client.get("/api/companies/TSM")
    assert r.status_code == 200 and r.json()["status"] == "unsupported" and "IFRS" in r.json()["reason"] and r.json()["name"] == "Taiwan Semi"
    assert client.post("/api/companies/TSM/valuation", json={"assumptions": {}}).status_code == 422


def test_no_revenue_is_unsupported(fake_data):
    f = F.model_copy(update={"ttm": None, "annual": []})
    fake_data.set_fundamentals(lambda t: f)
    r = client.get("/api/companies/T").json()
    assert r["status"] == "unsupported" and "revenue" in r["reason"]


def test_reliability_rules():
    ok = {"scenario_values": {"bear": 5, "base": 10, "bull": 15}, "data_quality": [], "history": [{"ebit_margin": 0.1}]}
    assert reliability(ok) == {"level": "ok", "reasons": []}
    assert reliability({**ok, "data_quality": [{"severity": "critical", "msg": "missing:capex"}]})["level"] == "low"
    neg = {**ok, "scenario_values": {"bear": -5, "base": -1, "bull": 3}}
    assert reliability(neg)["level"] == "unusable"  # profitable, base <= 0
    assert reliability({**neg, "history": [{"ebit_margin": -0.1}]})["level"] == "low"
    assert reliability({**ok, "scenario_values": {"bear": 12, "base": 10, "bull": 15}})["level"] == "low"
    assert reliability({**ok, "scenario_values": {"bear": 5, "base": float("nan"), "bull": 15}})["level"] == "unusable"


def test_payload_has_reliability():
    assert client.get("/api/companies/T").json()["reliability"]["level"] in ("ok", "low")


def test_valuation_gradient_flag_and_response_time():
    import time
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    url = "/api/companies/T/valuation?reverse=false"
    plain = client.post(url, json={"assumptions": a}).json()
    assert plain["gradient"] is None and plain["curvature"] is None
    r = client.post(url + "&gradient=true", json={"assumptions": a}).json()
    assert r["value_per_share"] == pytest.approx(plain["value_per_share"])
    assert r["gradient"]["ebit_margin_target"] > 0 and "terminal_growth" in r["curvature"]

    def best(q, n=15):
        ts = []
        for _ in range(n):
            t = time.perf_counter()
            client.post(q, json={"assumptions": a})
            ts.append(time.perf_counter() - t)
        return min(ts)
    assert best(url + "&gradient=true") < 2 * best(url)  # #70: under 2x the reverse=false response


def test_roic_endpoint():
    r = client.get("/api/companies/T/roic")
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["ticker"] == "T" and d["years"] and "sustainable_growth" in d


def test_reliability_flags_a_value_far_from_the_price():
    base = {"scenario_values": {"bear": 5, "base": 10, "bull": 15}, "data_quality": [], "history": [{"ebit_margin": 0.1}]}
    assert reliability({**base, "price": 12})["level"] == "ok"
    far = reliability({**base, "price": 2})  # base is 5x the price
    assert far["level"] == "low" and "3x" in far["reasons"][0]
    assert reliability({**base, "price": 40})["level"] == "low"  # base is a quarter of the price
    assert reliability({**base, "price": None})["level"] == "ok"  # no price, no comparison
