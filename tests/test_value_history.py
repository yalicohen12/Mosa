from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.backtest.runner import Skip
from app.container import build_container, get_container
from app.data.errors import DataError, TickerNotFound
from app.main import app
from app.services.value_history import ValueHistoryService, quarter_ends


def test_quarter_ends_cover_five_years_up_to_the_last_complete_quarter():
    q = quarter_ends(date(2026, 11, 21))
    assert q[0] == date(2021, 12, 31) and q[-1] == date(2026, 9, 30) and len(q) == 20
    assert q == sorted(q)
    assert quarter_ends(date(2026, 3, 31))[-1] == date(2026, 3, 31)  # on the quarter-end itself


class Data:
    def __init__(self):
        self.loads = 0

    def load(self, ticker):
        self.loads += 1
        if ticker == "NOPE":
            raise TickerNotFound(ticker)
        return "company", "market"


def fake_eval(skip_before=None, reason="no fiscal year reported in the prior 13 months"):
    def ev(company, market, asof, *, horizons, mc_n):
        assert horizons == () and mc_n == 0  # values only: no forward returns, no Monte Carlo
        if skip_before and asof < skip_before:
            raise Skip(reason)
        return {"price": 100.0, "bear": 80.0, "base": 120.0, "bull": 160.0, "blended": 120.0}
    return ev


def svc(**kw):
    return ValueHistoryService(Data(), evaluate_fn=fake_eval(**kw), today=lambda: date(2026, 11, 21))


def test_points_skip_dates_that_cannot_be_valued_and_are_cached():
    s = svc(skip_before=date(2023, 1, 1))
    h = s.get("aapl")
    assert h.ticker == "AAPL" and h.reason is None
    assert [p.asof for p in h.points][0] == date(2023, 3, 31) and len(h.points) == 15
    s.get("AAPL")
    assert s._data.loads == 1


def test_no_points_reports_why():
    h = svc(skip_before=date(2100, 1, 1), reason="model residual_income").get("JPM")
    assert h.points == [] and h.reason == "model residual_income"


def test_endpoint_shape_and_errors():
    s = svc()
    c = build_container()
    c.history = s
    app.dependency_overrides[get_container] = lambda: c
    try:
        client = TestClient(app)
        r = client.get("/api/companies/AAPL/value-history").json()
        assert r["ticker"] == "AAPL" and r["reason"] is None and len(r["points"]) == 20
        assert r["points"][0] == {"date": "2021-12-31", "price": 100.0, "bear": 80.0, "base": 120.0, "bull": 160.0, "blended": 120.0}
        assert "not a record" in r["method"]
        assert client.get("/api/companies/NOPE/value-history").status_code == 404
        assert client.get("/api/companies/1bad/value-history").status_code == 422
    finally:
        app.dependency_overrides.pop(get_container, None)


def test_non_positive_values_are_skipped_not_charted():
    def ev(company, market, asof, *, horizons, mc_n):
        blended = -5.0 if asof < date(2023, 1, 1) else 120.0
        return {"price": 100.0, "bear": 80.0, "base": 120.0, "bull": 160.0, "blended": blended}
    h = ValueHistoryService(Data(), evaluate_fn=ev, today=lambda: date(2026, 11, 21)).get("INTC")
    assert h.points[0].asof == date(2023, 3, 31) and all(p.blended > 0 for p in h.points)


def test_years_is_a_parameter_and_each_window_is_cached_separately():
    s = svc()
    assert len(s.get("AAPL").points) == 20 and len(s.get("AAPL", years=10).points) == 40
    assert s.get("AAPL", years=10).points[0].asof == date(2016, 12, 31)
    s.get("AAPL", years=10)
    assert s._data.loads == 2  # one load per window, repeat calls hit the cache


def test_histories_persist_to_disk_and_a_new_process_reuses_them(tmp_path):
    a = ValueHistoryService(Data(), evaluate_fn=fake_eval(), today=lambda: date(2026, 11, 21), store_dir=tmp_path)
    h = a.get("AAPL", years=10)
    b = ValueHistoryService(Data(), evaluate_fn=fake_eval(), today=lambda: date(2026, 11, 21), store_dir=tmp_path)
    assert b.get("AAPL", years=10) == h and b._data.loads == 0
    assert b.peek("AAPL", 10) == h and b.peek("MSFT", 10) is None  # peek never computes


def test_a_stale_disk_entry_is_recomputed(tmp_path):
    a = ValueHistoryService(Data(), evaluate_fn=fake_eval(), today=lambda: date(2026, 11, 21), store_dir=tmp_path)
    a.get("AAPL")
    b = ValueHistoryService(Data(), evaluate_fn=fake_eval(), today=lambda: date(2026, 11, 23), store_dir=tmp_path)  # two days later
    b.get("AAPL")
    assert b._data.loads == 1


def test_an_entry_from_an_older_rule_set_is_recomputed(tmp_path):
    day = lambda: date(2026, 11, 21)  # noqa: E731
    a = ValueHistoryService(Data(), evaluate_fn=fake_eval(), today=day, store_dir=tmp_path)
    a.get("AAPL")
    f = tmp_path / "AAPL_5.json"
    f.write_text(f.read_text().replace('"model": ', '"model": 0, "was": '))  # saved under defaults version 0
    b = ValueHistoryService(Data(), evaluate_fn=fake_eval(), today=day, store_dir=tmp_path)
    b.get("AAPL")
    assert b._data.loads == 1


def test_long_prices_come_from_the_backtest_loader_and_a_missing_history_is_an_error(monkeypatch):
    from app.jobs import backtest as bt
    from app.repositories.history import LiveHistoryData

    s = ValueHistoryService(LiveHistoryData(None))
    monkeypatch.setattr(bt, "load_prices", lambda t, max_age_days=None: f"series:{t}:{max_age_days}")
    assert s.prices("aapl") == "series:AAPL:3"
    monkeypatch.setattr(bt, "load_prices", lambda t, max_age_days=None: None)
    with pytest.raises(DataError):
        s.prices("AAPL")
