"""#107 / ADR 030: the provenance tree from value per share to the filing each reported input came from."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.data.errors import TickerNotFound
from app.data.models import Bar, FactSource, PriceHistory
from app.main import app
from tests.engine.test_defaults import company
from tests.fakes import FakeMarketData, injected

client = TestClient(app)


def src(tag, accn="0000320193-26-000001", fallback=False):
    return FactSource(tag=tag, accn=accn, form="10-Q", filed=date(2026, 1, 30), fallback=fallback)


@pytest.fixture
def fund():
    f = company(0.06, 0.2)
    f.cik = 320193
    f.ttm.sources = {"revenue": src("SalesRevenueNet", fallback=True), "cash": src("CashAndCashEquivalentsAtCarryingValue"),
                     "debt_current": src("DebtCurrent"), "debt_noncurrent": src("LongTermDebtNoncurrent"),
                     "operating_leases": src("OperatingLeaseLiability")}
    f.quarterly[-1].sources = {"diluted_shares": src("WeightedAverageNumberOfDilutedSharesOutstanding")}
    f.quarterly[-1].period.fiscal_quarter = 1
    return f


@pytest.fixture
def served(fund):
    bars = [Bar(date=date(2021, 1, 1), open=50, high=50, low=50, close=50, adj_close=50, volume=1)]
    px = PriceHistory(ticker="T", bars=bars, last_price=60.0, last_date=bars[-1].date, sector="Tech", industry="Software")

    def get(t):
        if t == "NOPE":
            raise TickerNotFound("NOPE")
        return fund
    with injected(app, FakeMarketData(get, lambda t: px)):
        yield


def test_tree_runs_from_value_per_share_to_filing_links(served):
    r = client.get("/api/companies/T/provenance")
    assert r.status_code == 200
    d = r.json()
    nodes = {n["id"]: n for n in d["nodes"]}
    ids = [n["id"] for n in d["nodes"]]
    assert d["root"] == "vps" and len(ids) == len(set(ids))
    assert nodes["vps"]["children"] == ["equity", "shares"] and nodes["equity"]["children"] == ["ev", "bridge"]
    assert nodes["ev"]["children"] == ["pv_fcff", "pv_tv"] and nodes["pv_fcff"]["children"] == ["rev_fcff"]
    # the root is the headline base value
    base = client.get("/api/companies/T").json()["scenario_values"]["base"]
    assert nodes["vps"]["value"] == pytest.approx(base)
    # every child id exists; every leaf names the XBRL tag and links to the EDGAR filing
    leaves = [n for n in nodes.values() if not n["children"]]
    assert leaves and all(c in nodes for n in nodes.values() for c in n["children"])
    for n in leaves:
        s = n["source"]
        assert s is not None, n["id"]
        assert s["url"] == "https://www.sec.gov/Archives/edgar/data/320193/000032019326000001/0000320193-26-000001-index.htm"
    # fallback tags are marked; preferred ones are not
    assert nodes["rev_fcff"]["source"]["fallback"] is True and nodes["rev_fcff"]["source"]["tag"] == "SalesRevenueNet"
    assert nodes["cash_only"]["source"]["fallback"] is False
    assert nodes["shares"]["source"]["fp"] == "Q1"


def test_bridge_children_add_up_to_the_bridge_items(served):
    nodes = {n["id"]: n for n in client.get("/api/companies/T/provenance").json()["nodes"]}
    assert nodes["debt"]["value"] == pytest.approx(nodes["debt_current"]["value"] + nodes["debt_noncurrent"]["value"])
    assert nodes["bridge"]["value"] == pytest.approx(nodes["cash"]["value"] - nodes["debt"]["value"] - nodes["leases"]["value"])


def test_unknown_ticker_is_404(served):
    assert client.get("/api/companies/NOPE/provenance").status_code == 404
