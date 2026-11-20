import pytest
from fastapi.testclient import TestClient

from app.engine.schemas import Assumptions
from app.main import app
from app.repositories.snapshots import SnapshotRecord, SnapshotRepository
from app.services.snapshots import SnapshotService, Valued
from tests.engine.test_dcf_golden import A
from tests.test_api import fake_data  # noqa: F401  (autouse fixture: fake fundamentals, prices and macro)

client = TestClient(app)


class FakeValuator:
    def __init__(self) -> None:
        self.calls: list[tuple[str, float]] = []

    def value(self, ticker: str, assumptions: Assumptions) -> Valued:
        self.calls.append((ticker, assumptions.wacc))
        return Valued(value_per_share=100 * assumptions.revenue_growth_y1, price=50.0, price_as_of="2026-11-20",
                      data_version="n14:FY2025:2026-11-20", inputs_digest={"revenue_ttm": 1000.0, "ticker": ticker})


def _svc(times: list[str] | None = None) -> tuple[SnapshotService, FakeValuator]:
    it = iter(times or [f"2026-11-21T00:00:0{i}.000+00:00" for i in range(10)])
    v = FakeValuator()
    return SnapshotService(SnapshotRepository(), v, "test", clock=lambda: next(it)), v


def test_service_recomputes_value_and_stores_versions():
    svc, v = _svc()
    s = svc.create("aapl", A(revenue_growth_y1=0.12), label="first look", note="why")
    assert v.calls == [("AAPL", A().wacc)]
    assert s.ticker == "AAPL" and s.value_per_share == pytest.approx(12.0)
    assert (s.data_version, s.engine_version, s.assumptions_version) == ("n14:FY2025:2026-11-20", "test", 1)
    [got] = svc.list("AAPL")
    assert got == s  # JSON columns round-trip into the same typed record
    assert isinstance(got.assumptions, Assumptions) and got.assumptions.revenue_growth_y1 == 0.12


def test_list_is_newest_first_per_ticker_and_user():
    svc, _ = _svc()
    a = svc.create("AAPL", A(revenue_growth_y1=0.10))
    b = svc.create("AAPL", A(revenue_growth_y1=0.11))
    svc.create("MSFT", A())
    svc.create("AAPL", A(), user_id="someone-else")
    assert [s.id for s in svc.list("AAPL")] == [b.id, a.id]
    assert len(svc.list("AAPL", limit=1)) == 1


def test_repository_revalidates_on_read(tmp_path):
    repo = SnapshotRepository()
    rec = SnapshotRecord(id="x", ticker="T", assumptions=A(), assumptions_version=1, data_version="d", engine_version="e",
                         value_per_share=1.0, inputs_digest={}, created_at="t")
    repo.add(rec)
    assert repo.list_for("T")[0].assumptions == A()


def test_api_create_and_list_recomputes_on_server():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    expected = client.post("/api/companies/T/valuation?reverse=false", json={"assumptions": a}).json()["value_per_share"]
    r = client.post("/api/companies/T/snapshots", json={"assumptions": a, "label": "base", "value_per_share": 1e9})
    assert r.status_code == 201
    s = r.json()
    assert s["value_per_share"] == pytest.approx(expected)  # a client-sent value is ignored
    assert s["ticker"] == "T" and s["label"] == "base" and s["price"] == 60.0 and s["data_version"].startswith("n")
    lst = client.get("/api/companies/T/snapshots").json()
    assert [x["id"] for x in lst] == [s["id"]]


def test_api_rejects_bad_input():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    assert client.post("/api/companies/T/snapshots", json={"assumptions": a, "label": "x" * 81}).status_code == 422
    assert client.get("/api/companies/T/snapshots?limit=0").status_code == 422
    assert client.post("/api/companies/NOPE/snapshots", json={"assumptions": a}).status_code == 404
