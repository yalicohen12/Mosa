import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories.scenarios import DuplicateName, ScenarioRepository
from app.services.scenarios import InvalidName, ScenarioNotFound, ScenarioService
from tests.engine.test_dcf_golden import A
from tests.test_api import fake_data  # noqa: F401  (autouse fixture: fake fundamentals, prices and macro)

client = TestClient(app)


def _svc() -> ScenarioService:
    it = iter(f"2026-11-21T00:00:{i:02d}.000+00:00" for i in range(60))
    return ScenarioService(ScenarioRepository(), clock=lambda: next(it))


def test_create_list_get_roundtrip_and_name_cleanup():
    svc = _svc()
    s = svc.create("aapl", "  my   bull case ", A(revenue_growth_y1=0.2))
    assert s.ticker == "AAPL" and s.name == "my bull case" and s.assumptions_version == 1
    assert svc.get(s.id) == s
    assert [x.id for x in svc.list("AAPL")] == [s.id]
    assert svc.list("MSFT") == [] and svc.list("AAPL", user_id="someone-else") == []


def test_duplicate_name_per_ticker_and_user():
    svc = _svc()
    svc.create("AAPL", "bull", A())
    with pytest.raises(DuplicateName):
        svc.create("AAPL", "bull", A())
    svc.create("MSFT", "bull", A())                     # other ticker: fine
    svc.create("AAPL", "bull", A(), user_id="other")    # other user: fine


def test_update_rename_and_assumptions_and_clash():
    svc = _svc()
    a = svc.create("AAPL", "a", A())
    b = svc.create("AAPL", "b", A())
    u = svc.update(a.id, name="a2", assumptions=A(revenue_growth_y1=0.3))
    assert u.name == "a2" and u.assumptions.revenue_growth_y1 == 0.3 and u.updated_at > a.updated_at
    assert svc.get(a.id) == u
    assert svc.update(a.id, name="a2").name == "a2"     # own name: not a clash
    with pytest.raises(DuplicateName):
        svc.update(b.id, name="a2")
    assert [x.id for x in svc.list("AAPL")][0] == a.id  # most recently updated first
    with pytest.raises(InvalidName):
        svc.update(a.id, name="   ")


def test_delete_and_not_found():
    svc = _svc()
    s = svc.create("AAPL", "x", A())
    svc.delete(s.id)
    with pytest.raises(ScenarioNotFound):
        svc.get(s.id)
    with pytest.raises(ScenarioNotFound):
        svc.delete(s.id)


def test_api_crud_and_409():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    r = client.post("/api/companies/T/scenarios", json={"name": "bull", "assumptions": a})
    assert r.status_code == 201
    s = r.json()
    assert s["ticker"] == "T" and s["name"] == "bull" and s["assumptions"]["revenue_growth_y1"] == a["revenue_growth_y1"]
    dup = client.post("/api/companies/T/scenarios", json={"name": "bull", "assumptions": a})
    assert dup.status_code == 409 and dup.json()["code"] == "duplicate_name"
    assert [x["id"] for x in client.get("/api/companies/T/scenarios").json()] == [s["id"]]
    a2 = {**a, "revenue_growth_y1": a["revenue_growth_y1"] + 0.01}
    u = client.put(f"/api/scenarios/{s['id']}", json={"name": "bull 2", "assumptions": a2}).json()
    assert u["name"] == "bull 2" and u["assumptions"]["revenue_growth_y1"] == pytest.approx(a2["revenue_growth_y1"])
    assert client.delete(f"/api/scenarios/{s['id']}").status_code == 204
    assert client.delete(f"/api/scenarios/{s['id']}").status_code == 404
    assert client.put(f"/api/scenarios/{s['id']}", json={"name": "x"}).status_code == 404


def test_api_rejects_bad_input():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    assert client.post("/api/companies/T/scenarios", json={"name": "", "assumptions": a}).status_code == 422
    assert client.post("/api/companies/T/scenarios", json={"name": "x" * 81, "assumptions": a}).status_code == 422
    assert client.post("/api/companies/NOPE/scenarios", json={"name": "x", "assumptions": a}).status_code == 404
    assert client.put("/api/scenarios/not-an-id", json={"name": "x"}).status_code == 422
