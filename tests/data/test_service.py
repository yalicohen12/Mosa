from datetime import date

import pytest

from app.data import edgar, service
from app.data.errors import EdgarUnavailable
from tests.data.test_normalize import REV, build, fact, mk


@pytest.fixture
def net(monkeypatch):
    calls = {"facts": 0, "accn": None}
    monkeypatch.setattr(edgar, "resolve_ticker", lambda t: (1, "T Corp"))
    monkeypatch.setattr(edgar, "fetch_submissions", lambda c, **kw: {"sic": "3571"})
    monkeypatch.setattr(edgar, "latest_financial_accession", lambda c: calls["accn"])

    def facts(cik, refresh=False, **kw):
        from app.data import cache
        calls["facts"] += 1
        cache.put_raw("companyfacts:0000000001", b"{}")
        if calls.get("fail"):
            raise EdgarUnavailable("down")
        return calls.get("facts_doc") or mk()
    monkeypatch.setattr(edgar, "fetch_companyfacts", facts)
    return calls


def test_second_call_uses_cache_and_refresh_refetches(net):
    a = service.get_fundamentals("t")
    service.get_fundamentals("T")
    assert net["facts"] == 1 and a.sector_model == "fcff"
    service.get_fundamentals("T", refresh=True)
    assert net["facts"] == 2


def test_offline_falls_back_to_cache_with_flag(net):
    service.get_fundamentals("T")
    net["fail"] = True
    f = service.get_fundamentals("T", refresh=True)
    assert any(x.code == "stale_data:edgar" for x in f.quality.flags)


def test_offline_without_cache_raises(net):
    net["fail"] = True
    with pytest.raises(EdgarUnavailable):
        service.get_fundamentals("T")


def _with_accn(doc, accn):
    doc["facts"]["us-gaap"]["Revenues"]["units"]["USD"][-1]["accn"] = accn
    return doc


def test_unchanged_filing_skips_companyfacts_download(net):
    net["accn"] = "0001-25-000001"
    net["facts_doc"] = _with_accn(mk(), "0001-25-000001")
    service.get_fundamentals("T")
    assert net["facts"] == 1
    service.get_fundamentals("T", refresh=True)  # submissions says nothing new: no companyfacts download
    assert net["facts"] == 1
    net["accn"] = "0001-25-000002"  # a new 10-Q appeared
    net["facts_doc"] = _with_accn(mk(), "0001-25-000002")
    service.get_fundamentals("T", refresh=True)
    assert net["facts"] == 2


def test_marker_not_recorded_while_companyfacts_lags(net):
    net["accn"] = "0001-25-000009"  # submissions already shows it, companyfacts does not contain it yet
    service.get_fundamentals("T")
    service.get_fundamentals("T", refresh=True)
    assert net["facts"] == 2  # so the next refresh downloads again instead of trusting a stale document


def test_edgar_down_for_check_falls_back_to_full_fetch(net, monkeypatch):
    def down(c):
        raise EdgarUnavailable("down")
    monkeypatch.setattr(edgar, "latest_financial_accession", down)
    service.get_fundamentals("T")
    assert net["facts"] == 1
