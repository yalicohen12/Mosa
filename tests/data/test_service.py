from datetime import date

import pytest

from app.data import edgar, service
from app.data.errors import EdgarUnavailable
from tests.data.test_normalize import REV, build, fact, mk


@pytest.fixture
def net(monkeypatch):
    calls = {"facts": 0}
    monkeypatch.setattr(edgar, "resolve_ticker", lambda t: (1, "T Corp"))
    monkeypatch.setattr(edgar, "fetch_submissions", lambda c: {"sic": "3571"})

    def facts(cik, refresh=False, **kw):
        from app.data import cache
        calls["facts"] += 1
        cache.put_raw("companyfacts:0000000001", b"{}")
        if calls.get("fail"):
            raise EdgarUnavailable("down")
        return mk()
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
