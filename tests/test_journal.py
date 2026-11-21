"""Decision journal and calibration (#116)."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.data.models import Bar, PriceHistory
from app.engine.calibration import MIN_RESOLVED, bins, brier, report, split_factor
from app.main import app
from app.repositories.journal import JournalRepository
from app.services.journal import EntryNotFound, InvalidEntry, JournalService, close_on
from tests.test_api import fake_data  # noqa: F401  (autouse fixture: fake fundamentals, prices and macro)

client = TestClient(app)


def _bar(d: date, close: float) -> Bar:
    return Bar(date=d, open=close, high=close, low=close, close=close, adj_close=close, volume=1.0)


def _history(splits: list[tuple[date, float]] | None = None) -> PriceHistory:
    bars = [_bar(date(2026, 1, 2), 100.0), _bar(date(2026, 6, 30), 30.0), _bar(date(2026, 7, 6), 31.0)]
    return PriceHistory(ticker="T", bars=bars, splits=splits or [], last_price=100.0, last_date=date(2026, 1, 2))


def _svc(today: str, h: PriceHistory) -> JournalService:
    return JournalService(JournalRepository(), lambda t: h, clock=lambda: f"{today}T12:00:00.000+00:00")


# ---- engine ----

def test_brier_and_bins():
    pairs = [(0.9, True), (0.8, True), (0.7, False), (0.2, False), (0.1, False)]
    assert brier(pairs) == pytest.approx((0.01 + 0.04 + 0.49 + 0.04 + 0.01) / 5)
    b = bins(pairs)
    assert [x.n for x in b] == [1, 1, 0, 1, 2]
    assert b[4].stated == pytest.approx(0.85) and b[4].realised == 1.0 and b[2].stated is None


def test_report_hidden_until_five_and_suggests_widening():
    r = report([(0.6, True)] * (MIN_RESOLVED - 1), [])
    assert not r.ready and r.brier is None and "1 more thesis" in r.message
    r = report([(0.6, True)] * MIN_RESOLVED, [True, False, False, True, False])
    assert r.ready and r.brier == pytest.approx(0.16) and r.band_hit_rate == pytest.approx(0.4) and r.widen_bands
    assert "widen" in r.message


def test_split_factor_counts_only_splits_inside_the_window():
    s = [(date(2025, 1, 1), 2.0), (date(2026, 3, 1), 4.0)]
    assert split_factor(s, date(2026, 1, 2), date(2026, 6, 30)) == 4.0


# ---- service ----

def test_band_check_uses_split_adjusted_price_on_review_date():
    # entry at 100 with band 80..120; a 4:1 split, then 30 on the review date = 120 in the entry's share basis: a hit
    h = _history([(date(2026, 3, 1), 4.0)])
    e = _svc("2026-01-02", h).create("t", "Margins recover", 0.7, date(2026, 6, 30), value=110.0, p10=80.0, p90=120.0)
    assert e.price_at_entry == 100.0 and e.band_hit is None
    later = _svc("2026-07-10", h)
    [r] = later.list()
    assert r.price_at_review == pytest.approx(120.0) and r.band_hit is True
    assert close_on(h, date(2026, 7, 4)) == 30.0  # a weekend review date uses the prior close


def test_invalid_entries_are_rejected():
    s = _svc("2026-01-02", _history())
    with pytest.raises(InvalidEntry):
        s.create("T", "x", 0.5, date(2026, 1, 1))            # review date in the past
    with pytest.raises(InvalidEntry):
        s.create("T", "x", 0.5, date(2026, 6, 1), p10=90.0)  # one band edge only
    with pytest.raises(InvalidEntry):
        s.create("T", "  ", 0.5, date(2026, 6, 1))
    with pytest.raises(EntryNotFound):
        s.resolve("nope", True)


def test_report_from_resolved_entries():
    s = _svc("2026-01-02", _history())
    ids = [s.create("T", f"thesis {i}", p, date(2026, 6, 1)).id for i, p in enumerate([0.9, 0.8, 0.7, 0.6, 0.3])]
    for i, o in zip(ids, [True, True, False, True, False], strict=True):
        s.resolve(i, o)
    r = s.report()
    assert r.ready and r.resolved == 5 and r.brier == pytest.approx((0.01 + 0.04 + 0.49 + 0.16 + 0.09) / 5)
    s.resolve(ids[0], None)  # re-open
    assert not s.report().ready


# ---- API ----

def test_journal_api_round_trip():
    review = (date.today() + timedelta(days=90)).isoformat()
    r = client.post("/api/journal", json={"ticker": "T", "thesis": "Value above price within a year", "probability": 0.65,
                                          "review_date": review, "mc_p10": 50.0, "mc_p90": 150.0})
    assert r.status_code == 201, r.text
    e = r.json()
    assert e["ticker"] == "T" and e["price_at_entry"] and e["outcome"] is None
    assert client.put(f"/api/journal/{e['id']}/outcome", json={"outcome": True}).json()["outcome"] is True
    assert [x["id"] for x in client.get("/api/journal").json()] == [e["id"]]
    cal = client.get("/api/journal/calibration").json()
    assert cal["resolved"] == 1 and cal["ready"] is False
    assert client.delete(f"/api/journal/{e['id']}").status_code == 204
    assert client.delete(f"/api/journal/{e['id']}").status_code == 404


def test_journal_api_rejects_bad_input():
    past = (date.today() - timedelta(days=1)).isoformat()
    assert client.post("/api/journal", json={"ticker": "T", "thesis": "x", "probability": 0.5, "review_date": past}).status_code == 422
    assert client.post("/api/journal", json={"ticker": "T", "thesis": "x", "probability": 1.5,
                                             "review_date": "2030-01-01"}).status_code == 422
