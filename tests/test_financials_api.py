from fastapi.testclient import TestClient

from app.main import app
from app.services.financials import LINES
from tests.test_api import fake_data  # noqa: F401  (autouse fixture: fake fundamentals, prices and macro)

client = TestClient(app)


def test_statements_cover_every_line_and_period():
    r = client.get("/api/companies/T/financials")
    assert r.status_code == 200
    d = r.json()
    assert [x["key"] for x in d["lines"]] == [k for k, _, _ in LINES]
    assert {x["statement"] for x in d["lines"]} == {"income", "balance", "cashflow"}
    assert d["annual"] and all(c["kind"] == "FY" and c["label"].startswith("FY") for c in d["annual"])
    assert [c["end"] for c in d["annual"]] == sorted(c["end"] for c in d["annual"])  # oldest first
    col = d["annual"][-1]
    assert set(col["values"]) == {k for k, _, _ in LINES}
    assert col["values"]["revenue"] is not None


def test_unknown_ticker_is_404_with_code():
    r = client.get("/api/companies/NOPE/financials")
    assert r.status_code == 404 and r.json()["code"] == "ticker_not_found"


def test_bad_ticker_rejected():
    assert client.get("/api/companies/%24%24/financials").status_code == 422
