import math

from fastapi.testclient import TestClient

from app.main import app
from tests.test_relative_api import fake_data  # noqa: F401  (autouse fixture: fake FIN company with a financials block)

client = TestClient(app)


def test_ri_company_valuation_sensitivity_mc():
    c = client.get("/api/companies/FIN").json()
    assert c["status"] == "ready" and c["model"] == "ri" and set(c["default_assumptions"]) == {"bear", "base", "bull"}
    assert all(math.isfinite(v) for v in c["scenario_values"].values()) and c["history"]
    a = c["default_assumptions"]["base"]
    v = client.post("/api/companies/FIN/valuation", json={"assumptions": a}).json()
    assert v["value_per_share"] == c["scenario_values"]["base"] and len(v["rows"]) == 10
    s = client.post("/api/companies/FIN/sensitivity", json={"assumptions": a}).json()
    assert s["x"]["param"] == "cost_of_equity" and s["y"]["param"] == "roe_end"
    m = client.post("/api/companies/FIN/montecarlo", json={"assumptions": a, "n": 2000}).json()
    p = m["percentiles"]
    assert p["p5"] < p["p50"] < p["p95"]
    assert client.post("/api/companies/FIN/montecarlo/defaults", json={"assumptions": a}).status_code == 200


def test_fcff_assumptions_rejected_for_financials():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    assert client.post("/api/companies/FIN/valuation", json={"assumptions": a}).status_code == 422
