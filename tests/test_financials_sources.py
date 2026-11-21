"""#107: each Financials cell carries its XBRL tag, accession and an EDGAR link."""
from datetime import date

from app.data.normalize import normalize
from app.services.financials import FinancialsService, filing_url
from tests.data.test_normalize import INST, mk


def test_cells_link_to_their_filing():
    f = normalize(mk([INST("Assets", [("2024-12-31", 5000)])]), ticker="T", cik=320193, today=date(2025, 6, 1))
    st = FinancialsService(lambda t: f).statements("T")
    fy = st.annual[-1]
    src = fy.sources["revenue"]
    assert src.tag == "Revenues" and src.form == "10-K"
    assert src.url == "https://www.sec.gov/Archives/edgar/data/320193/a20250201/a-2025-02-01-index.htm"
    assert "gross_profit" not in fy.sources  # computed line: no single filing
    assert all(fy.values[k] is not None for k in fy.sources)
    assert st.ttm is None or all(s.derived for k, s in st.ttm.sources.items() if k in ("revenue", "cfo"))


def test_filing_url_needs_an_accession():
    assert filing_url(1, "") is None
    assert filing_url(320193, "0000320193-26-000105").endswith("/000032019326000105/0000320193-26-000105-index.htm")
