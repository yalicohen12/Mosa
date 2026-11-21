"""Portable valuation files, mosa.valuation/1 (#23)."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.snapshots import Valued
from app.services.valuation_file import FORMAT, FileMonteCarlo, MosaValuationFile, ValuationFileService
from tests.engine.test_dcf_golden import A
from tests.test_api import fake_data  # noqa: F401  (autouse fixture: fake fundamentals, prices and macro)

client = TestClient(app)
SCHEMA = Path(__file__).resolve().parent.parent / "docs" / "schemas" / "mosa.valuation-1.schema.json"


class FakeValuator:
    def __init__(self, data_version: str = "n15:FY2025:2026-11-20", price: float = 50.0) -> None:
        self.data_version, self.price = data_version, price

    def value(self, ticker: str, assumptions) -> Valued:
        return Valued(value_per_share=100 * assumptions.revenue_growth_y1, price=self.price, price_as_of="2026-11-20",
                      data_version=self.data_version, inputs_digest={})


def test_export_then_import_reproduces_value_when_data_unchanged():
    svc = ValuationFileService(FakeValuator(), "v1", clock=lambda: "2026-11-21T00:00:00+00:00")
    f = svc.export("aapl", A(revenue_growth_y1=0.12), FileMonteCarlo(seed=7), note="thesis")
    assert (f.format, f.ticker, f.model, f.note) == (FORMAT, "AAPL", "dcf", "thesis")
    assert f.result.value_per_share == pytest.approx(12.0) and f.result.margin_of_safety == pytest.approx(1 - 50 / 12)
    back = MosaValuationFile.model_validate_json(f.model_dump_json())  # a file survives a disk round trip
    imp = svc.import_(back)
    assert imp.value_now == f.result.value_per_share and not imp.data_changed and not imp.engine_changed
    assert imp.file.montecarlo is not None and imp.file.montecarlo.seed == 7


def test_import_reports_data_and_engine_changes():
    f = ValuationFileService(FakeValuator(), "v1").export("AAPL", A(revenue_growth_y1=0.12))
    imp = ValuationFileService(FakeValuator(data_version="n15:FY2026:2026-12-01", price=40.0), "v2").import_(f)
    assert imp.data_changed and imp.engine_changed
    assert imp.price_now == 40.0 and imp.file.data.price == 50.0


def test_api_round_trip_recomputes_and_ignores_file_values():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    expected = client.post("/api/companies/T/valuation?reverse=false", json={"assumptions": a}).json()["value_per_share"]
    r = client.post("/api/companies/T/valuation-file", json={"assumptions": a, "montecarlo": {"seed": 3}})
    assert r.status_code == 200
    f = r.json()
    assert f["format"] == "mosa.valuation/1" and f["result"]["value_per_share"] == pytest.approx(expected)
    f["result"]["value_per_share"] = 1e9  # a tampered value is reported as the file's claim, never trusted
    imp = client.post("/api/valuation-file/import", json=f).json()
    assert imp["value_now"] == pytest.approx(expected) and imp["data_changed"] is False
    assert imp["file"]["result"]["value_per_share"] == 1e9


@pytest.mark.parametrize("mutate, field", [
    (lambda f: f.update(format="mosa.valuation/2"), "format"),
    (lambda f: f.update(ticker="not a ticker!"), "ticker"),
    (lambda f: f.update(extra_field=1), "extra_field"),
    (lambda f: f["assumptions"].update(wacc_override=5.0), "wacc_override"),
])
def test_invalid_file_is_a_readable_422(mutate, field):
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    f = client.post("/api/companies/T/valuation-file", json={"assumptions": a}).json()
    mutate(f)
    r = client.post("/api/valuation-file/import", json=f)
    assert r.status_code == 422
    assert field in json.dumps(r.json())


def test_unknown_company_in_file_is_404():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    f = client.post("/api/companies/T/valuation-file", json={"assumptions": a}).json()
    f["ticker"] = "NOPE"
    assert client.post("/api/valuation-file/import", json=f).status_code == 404


def test_committed_json_schema_matches_model():
    doc = json.loads(SCHEMA.read_text())
    assert doc["$id"] == "mosa.valuation/1"
    assert {k: v for k, v in doc.items() if not k.startswith("$schema") and k != "$id"} == MosaValuationFile.model_json_schema()
