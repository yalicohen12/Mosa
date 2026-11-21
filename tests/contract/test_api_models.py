"""Response models (ADR 020) describe the payloads exactly: nothing dropped, nothing renamed, fixtures in sync."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, TypeAdapter

from app.api.models import CompanyView, PeersView, RelativeView
from app.main import app
from tests.test_relative_api import fake_data  # noqa: F401  (autouse: fake DCF company T and RI company FIN)

client = TestClient(app)
FIX = Path(__file__).resolve().parents[2] / "web" / "src" / "fixtures"


@pytest.mark.parametrize("ticker", ["T", "FIN"])
def test_company_response_is_the_service_payload(ticker, fake_data):  # noqa: F811
    payload = fake_data.container.companies.get(ticker).payload
    assert client.get(f"/api/companies/{ticker}").json() == json.loads(json.dumps(payload))


def test_unsupported_company_keeps_its_shape(fake_data):  # noqa: F811
    from app.data.errors import NoFinancials

    def nofin(t):
        raise NoFinancials("no us-gaap facts")
    fake_data.set_fundamentals(nofin)
    r = client.get("/api/companies/TSM").json()
    assert r == {"status": "unsupported", "reason": "Foreign private issuer: files IFRS (20-F/40-F), not supported", "ticker": "TSM", "name": ""}
    rel = client.get("/api/companies/TSM/relative")  # used to raise KeyError: no sector_model on this payload
    assert rel.status_code == 200 and rel.json()["status"] == "unsupported"


@pytest.mark.parametrize("ticker", ["T", "FIN"])
def test_relative_response_validates_strictly(ticker):
    body = client.get(f"/api/companies/{ticker}/relative").json()
    TypeAdapter(RelativeView).validate_python(body)
    PeersView.model_validate(client.get(f"/api/companies/{ticker}/peers").json())


FIXTURES: dict[str, TypeAdapter[BaseModel]] = {
    "company.json": TypeAdapter(CompanyView), "company-ri.json": TypeAdapter(CompanyView), "company-ri-sofi.json": TypeAdapter(CompanyView),
    "relative.json": TypeAdapter(RelativeView), "relative-ri.json": TypeAdapter(RelativeView),
}


@pytest.mark.parametrize("name", sorted(FIXTURES))
def test_web_fixture_matches_contract(name):
    FIXTURES[name].validate_python(json.loads((FIX / name).read_text()))
