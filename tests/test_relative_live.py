"""#10: POST /relative values the DCF side from the user's live assumptions."""
import pytest

from app.services import relative as rapi
from tests.test_relative_api import client, fake_data  # noqa: F401  (autouse fixture with stubbed data)


def test_relative_post_uses_live_assumptions():
    # editing a DCF assumption must move the DCF bar and the blend; the defaults must round-trip to the GET view
    base = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    g = client.get("/api/companies/T/relative?dcf_weight=0.5").json()
    same = client.post("/api/companies/T/relative", json={"assumptions": base, "dcf_weight": 0.5}).json()
    assert same["dcf_source"] == "live" and g["dcf_source"] == "defaults"
    for k in ("low", "mid", "high"):
        assert same["dcf"][k] == pytest.approx(g["dcf"][k])
    edited = {**base, "ebit_margin_target": base["ebit_margin_target"] + 0.05}
    e = client.post("/api/companies/T/relative", json={"assumptions": edited, "dcf_weight": 0.5}).json()
    assert e["dcf"]["mid"] > g["dcf"]["mid"] and e["blended"]["mid"] > g["blended"]["mid"]
    assert e["dcf"]["low"] < e["dcf"]["mid"] < e["dcf"]["high"]
    dcf_bar = next(b for b in e["football_field"]["bars"] if b["kind"] == "dcf")
    assert dcf_bar["high"] == pytest.approx(e["dcf"]["high"])


def test_relative_post_rejects_wrong_model_and_bad_weight():
    base = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    assert client.post("/api/companies/T/relative", json={"assumptions": base, "dcf_weight": 2}).status_code == 422
    fin = client.get("/api/companies/FIN").json()["default_assumptions"]["base"]
    assert client.post("/api/companies/T/relative", json={"assumptions": fin, "dcf_weight": 0.5}).status_code == 422


def test_relative_post_for_financials_uses_ri_value():
    fin = client.get("/api/companies/FIN").json()["default_assumptions"]["base"]
    g = client.get("/api/companies/FIN/relative").json()
    r = client.post("/api/companies/FIN/relative", json={"assumptions": {**fin, "roe_end": fin["roe_end"] + 0.03}, "dcf_weight": 0.5}).json()
    assert r["status"] == "ready" and r["dcf"]["mid"] > g["dcf"]["mid"]


def test_live_range_keeps_default_spread():
    sv = {"bear": 80.0, "base": 100.0, "bull": 130.0}
    assert rapi.live_range(sv, 100.0) == {"low": 80.0, "mid": 100.0, "high": 130.0}
    assert rapi.live_range(sv, 200.0) == {"low": 160.0, "mid": 200.0, "high": 260.0}
    neg = {"bear": -30.0, "base": -10.0, "bull": 5.0}
    assert rapi.live_range(neg, 0.0) == {"low": -20.0, "mid": 0.0, "high": 15.0}
