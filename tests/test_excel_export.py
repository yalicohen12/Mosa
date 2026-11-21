"""Excel export with live formulas (#117): the evaluated workbook must reproduce the engine."""
import io

import formulas
import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.engine.dcf import value
from app.export.xlsx import ExportMeta, build_workbook
from app.main import app
from tests.engine.test_dcf_golden import BASE, A
from tests.test_api import fake_data  # noqa: F401  (autouse fixture: fake fundamentals, prices and macro)

client = TestClient(app)
META = ExportMeta("T", "Test Co", "2026-11-21", "dev", [("Data version", "n15")], [("wacc", "computed")])
CASES = {
    "gordon": A(),
    "exit_multiple_mid_year": A(terminal_method="exit_multiple", mid_year=True),
    "roic_sbc_hold_beta": A(terminal_roic=0.15, sbc_pct_rev=0.02, sbc_treatment="addback", growth_hold_years=1, terminal_wacc_delta=-0.01,
                            revenue_growth_end=0.03, ebit_margin_target=0.30, margin_converge_years=3, capex_pct_rev_end=0.08),
    "custom_path": A(growth_path=[0.2, 0.15, 0.1, 0.05, 0.03], revenue_growth_y1=0.2),
}


def _named(path, names: list[str]) -> dict[str, float]:
    """Evaluate the workbook's formulas (no Excel needed) and read the cells behind defined names."""
    wb = load_workbook(path)
    sol = formulas.ExcelModel().loads(str(path)).finish().calculate()
    by_ref = {str(k).split("]", 1)[1].replace("'", "").upper(): v for k, v in sol.items() if "]" in str(k)}  # '[f.xlsx]SHEET'!B2
    out = {}
    for n in names:
        (sheet, ref), = list(wb.defined_names[n].destinations)
        out[n] = float(by_ref[f"{sheet.upper()}!{ref.replace('$', '')}"].value[0][0])
    return out


@pytest.mark.parametrize("case", CASES)
def test_evaluated_workbook_matches_engine(case, tmp_path):
    a = CASES[case]
    path = tmp_path / f"{case}.xlsx"
    path.write_bytes(build_workbook(BASE, a, META))
    got = _named(path, ["VPS", "EV", "Equity", "PvTV", "SumPV"])
    r = value(BASE, a, reverse=False)
    assert got["VPS"] == pytest.approx(r.value_per_share, rel=1e-9, abs=1e-6)
    assert got["EV"] == pytest.approx(r.enterprise_value, rel=1e-9)
    assert got["Equity"] == pytest.approx(r.equity_value, rel=1e-9)
    assert got["PvTV"] == pytest.approx(r.terminal.pv_tv, rel=1e-9)
    assert got["SumPV"] == pytest.approx(r.sum_pv_fcff, rel=1e-9)


def test_inputs_are_live_cells(tmp_path):
    """Changing an input cell changes the value, so the workbook is a model, not a printout."""
    path = tmp_path / "w.xlsx"
    path.write_bytes(build_workbook(BASE, A(), META))
    wb = load_workbook(path)
    (sheet, ref), = list(wb.defined_names["WACC"].destinations)
    wb[sheet][ref.replace("$", "")].value = 0.12
    wb.save(path)
    assert _named(path, ["VPS"])["VPS"] == pytest.approx(value(BASE, A(wacc_override=0.12), reverse=False).value_per_share, rel=1e-9)


def test_provenance_and_notice(tmp_path):
    wb = load_workbook(io.BytesIO(build_workbook(BASE, A(), META)))
    assert wb.sheetnames == ["Inputs", "Forecast", "Valuation", "Provenance"]
    text = " ".join(str(c.value) for row in wb["Provenance"].iter_rows() for c in row if c.value)
    assert "SEC EDGAR" in text and "Not investment advice" in text and "n15" in text and "computed" in text


def test_provenance_links_each_reported_input_to_its_filing():
    meta = ExportMeta("T", "Test Co", "2026-11-21", "dev", [], [],
                      filings=[("Revenue (TTM)", "Revenues, 10-Q filed 2026-10-30, accession 0001-26-9",
                                "https://www.sec.gov/Archives/edgar/data/1/000126 9/0001-26-9-index.htm")])
    ws = load_workbook(io.BytesIO(build_workbook(BASE, A(), meta)))["Provenance"]
    row = next(r for r in ws.iter_rows() if r[0].value == "Revenue (TTM)")
    assert "accession 0001-26-9" in row[1].value and row[2].hyperlink.target.startswith("https://www.sec.gov/Archives/")
    assert any(r[0].value == "Where each reported input came from" for r in ws.iter_rows())


def test_filing_lines_from_fundamentals():
    from datetime import date

    from app.data.normalize import normalize
    from app.services.excel_export import filing_lines
    from tests.data.test_normalize import INST, mk
    f = normalize(mk([INST("Assets", [("2024-12-31", 5000)]), INST("CashAndCashEquivalentsAtCarryingValue", [("2024-12-31", 70), ("2025-03-31", 75)])]),
                  ticker="T", cik=7, today=date(2025, 6, 1))
    lines = {k: (v, u) for k, v, u in filing_lines(f)}
    rev = next(v for k, v in lines.items() if k.startswith("Revenue"))
    assert "Revenues" in rev[0] and rev[1].startswith("https://www.sec.gov/Archives/edgar/data/7/")
    assert any(k.startswith("Cash & equivalents (balance sheet") for k in lines)


def test_api_returns_workbook_and_refuses_bad_input():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    r = client.post("/api/companies/T/export.xlsx", json={"assumptions": a})
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert 'filename="T-' in r.headers["content-disposition"] and r.headers["content-disposition"].endswith('-dcf.xlsx"')
    wb = load_workbook(io.BytesIO(r.content))
    assert "Valuation" in wb.sheetnames and wb["Provenance"]["B3"].value.startswith("T")
    assert client.post("/api/companies/T/export.xlsx", json={"assumptions": {**a, "wacc_override": 5}}).status_code == 422
    assert client.post("/api/companies/NOPE/export.xlsx", json={"assumptions": a}).status_code == 404
