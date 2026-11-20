import pytest

from app.engine import relative as r
from app.engine.inputs import BaseInputs

BASE = BaseInputs(revenue_ttm=1000, fiscal_year_end=2025, debt=200, leases=50, minorities=10, preferred=0, cash=110, diluted_shares=100, price=20.0)
M = {"pe": 100.0, "pb": 500.0, "ps": 1000.0, "ev_sales": 1000.0, "ev_ebitda": 200.0, "ev_ebit": 150.0, "ev_fcf": -5.0}


def test_current_multiples_and_nm():
    m = r.current_multiples(M, BASE, 20.0)  # mcap 2000, ev = 2000+200+10-110 = 2100 (leases excluded)
    assert m["pe"] == pytest.approx(20) and m["ev_ebitda"] == pytest.approx(10.5) and m["ev_sales"] == pytest.approx(2.1)
    assert m["ev_fcf"] is None  # negative FCF -> n.m.
    assert r.current_multiples({**M, "pe": None}, BASE, 20.0)["pe"] is None


def test_implied_price_roundtrips_current_multiple():
    m = r.current_multiples(M, BASE, 20.0)
    for k in ("pe", "pb", "ps", "ev_sales", "ev_ebitda", "ev_ebit"):
        assert r.implied_price(k, m[k], M[k], BASE) == pytest.approx(20.0)


def test_implied_price_nm():
    assert r.implied_price("pe", 15, -1, BASE) is None and r.implied_price("pe", None, 10, BASE) is None
    assert r.implied_price("ev_sales", 0.1, 1000, BASE) is None  # EV 100 < net debt 100? -> equity <= 0 -> n.m.


def test_stats_min_peers_and_quartiles():
    assert r.stats([1, 2, None]) is None
    s = r.stats([1, 2, 3, 4, 5, None])
    assert (s["n"], s["median"], s["p25"], s["p75"], s["min"], s["max"]) == (5, 3, 2, 4, 1, 5)


def test_history_stats_percentile():
    series = [{"pe": float(i)} for i in range(1, 11)]
    s = r.history_stats(series, {"pe": 5.0})["pe"]
    assert s["median"] == 5.5 and s["percentile"] == 0.5 and r.history_stats(series, {"pe": 5.0})["pb"] is None


def test_composite_skips_nm_and_non_core():
    imp = {"pe": {"low": 10, "mid": 20, "high": 30}, "ev_ebitda": {"low": 20, "mid": 40, "high": 60}, "ev_ebit": None,
           "ps": {"low": 1, "mid": 2, "high": 3}}
    c = r.composite(imp)
    assert c["mid"] == 30 and c["basis"] == ["pe", "ev_ebitda"]  # ps ignored, ev_ebit n.m.
    assert r.composite({"ps": imp["ps"]}) is None


def test_blend_weights_and_fallbacks():
    d, x = {"low": 10, "mid": 20, "high": 30}, {"low": 30, "mid": 40, "high": 50}
    assert r.blend(d, x, 0.5)["mid"] == 30 and r.blend(d, x, 1.0)["mid"] == 20
    assert r.blend(d, None, 0.2) == {**d, "dcf_weight": 1.0} and r.blend(None, x)["dcf_weight"] == 0.0 and r.blend(None, None) is None


def test_football_field_bars():
    d = {"low": 10, "mid": 20, "high": 30}
    p = {k: None for k in r.MULTIPLES} | {"pe": d}
    ff = r.football_field(d, p, p, (8, 35), 22.0, d)
    assert [b["kind"] for b in ff["bars"]] == ["dcf", "peer", "history", "range52w", "blend"] and ff["price"] == 22.0
