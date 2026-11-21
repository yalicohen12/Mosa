"""Market rates (#109): FRED multi-series parsing, Treasury fallback, caching, never raising, and the cross-checks."""
from datetime import date

from app.data import rates
from app.data.models import RatePoint, Rates
from app.engine.schemas import Assumptions
from app.services.company_context import rate_context

FRED = ("observation_date,DGS1,DGS5,DGS10,DGS20,DGS30,T10YIE,BAA10Y\n"
        "2026-11-19,4.62,4.86,5.04,5.43,5.40,2.16,1.56\n"
        "2026-11-20,,,,,,2.15,\n")
TREASURY = ('Date,"1 Mo","1 Yr","2 Yr","5 Yr","10 Yr","20 Yr","30 Yr"\n'
            "11/21/2026,4.19,4.51,,4.71,4.92,5.34,\n"          # incomplete row (30 Yr blank): skipped
            "11/20/2026,4.19,4.51,4.63,4.71,4.92,5.34,5.31\n")


def test_parse_fred_multi_takes_each_columns_last_value():
    got = rates.parse_fred_multi(FRED)
    assert got["DGS30"] == (date(2026, 11, 19), 0.054)
    assert got["T10YIE"] == (date(2026, 11, 20), 0.0215)  # its own latest date, not the curve's
    assert rates.parse_fred_multi("") == {}


def test_parse_treasury_uses_newest_complete_row():
    got = rates.parse_treasury(TREASURY)
    assert got["30y"] == (date(2026, 11, 20), 0.0531) and got["1y"][1] == 0.0451


def test_get_rates_from_fred_then_cached(monkeypatch):
    calls = []
    monkeypatch.setattr(rates, "fetch_fred", lambda: calls.append(1) or rates.parse_fred_multi(FRED))
    r = rates.get_rates()
    assert r.curve["10y"].value == 0.0504 and r.curve["10y"].source == "FRED DGS10"
    assert r.breakeven_10y.value == 0.0215 and r.baa_spread.value == 0.0156 and not r.flags
    rates.get_rates()
    assert len(calls) == 1  # daily cache


def test_fred_down_falls_back_to_treasury_curve(monkeypatch):
    monkeypatch.setattr(rates, "fetch_fred", lambda: 1 / 0)
    monkeypatch.setattr(rates, "fetch_treasury", lambda: rates.parse_treasury(TREASURY))
    r = rates.get_rates()
    assert r.curve["30y"].source == "US Treasury par yield 30y" and r.curve["30y"].value == 0.0531
    assert r.breakeven_10y is None and r.baa_spread is None  # no free fallback for these
    assert [f.code for f in r.flags] == ["stale_data:fred_rates"]


def test_everything_down_never_raises(monkeypatch):
    monkeypatch.setattr(rates, "fetch_fred", lambda: 1 / 0)
    monkeypatch.setattr(rates, "fetch_treasury", lambda: 1 / 0)
    r = rates.get_rates()
    assert r.curve == {} and r.breakeven_10y is None


def _a(g: float) -> Assumptions:
    from tests.engine.test_dcf_golden import A
    return A(terminal_growth=g)


def test_rate_context_breakeven_warning_and_kd_cross_check():
    def pt(v: float) -> RatePoint:
        return RatePoint(value=v, as_of=date(2026, 11, 20), source="FRED X")
    prov = {"terminal_growth": "rf - 0.25%", "cost_of_debt_pretax": "TTM interest / average debt = 4.7%"}
    notes = rate_context(Rates(breakeven_10y=pt(0.0215), baa_spread=pt(0.0156)), _a(0.035), prov)
    assert [n["field"] for n in notes] == ["terminal_growth"]
    assert "breakeven" in prov["terminal_growth"] and "Baa spread" in prov["cost_of_debt_pretax"]
    assert rate_context(Rates(breakeven_10y=pt(0.0215)), _a(0.03), {}) == []  # within 1 pt: no note
    assert rate_context(Rates(), _a(0.035), {}) == []                           # no data: nothing


def test_rates_endpoint_shape():
    from fastapi.testclient import TestClient

    from app.main import app
    from tests.fakes import FakeMarketData, injected
    m = FakeMarketData(fundamentals=lambda t: 1 / 0, prices=lambda t: 1 / 0)
    m.rates_value = Rates(curve={"30y": RatePoint(value=0.054, as_of=date(2026, 11, 19), source="FRED DGS30")})
    with injected(app, m):
        r = TestClient(app).get("/api/system/rates")
    assert r.status_code == 200
    assert r.json() == {"curve": {"30y": {"value": 0.054, "as_of": "2026-11-19", "source": "FRED DGS30"}},
                        "breakeven_10y": None, "baa_spread": None, "notes": []}
