"""Filing events (#102): 8-K red/amber items, the restatement detector, data-quality notes and the API."""
from datetime import date

from app.data.events import Event, company_events, parse_8k, restatements
from app.services.company_context import event_notes

SUBM = {"filings": {"recent": {
    "form": ["8-K", "8-K", "10-Q", "8-K/A", "8-K"],
    "filingDate": ["2026-10-01", "2026-06-01", "2026-05-01", "2025-03-01", "2020-01-01"],
    "accessionNumber": ["0000001-26-000003", "0000001-26-000002", "0000001-26-000001", "0000001-25-000001", "0000001-20-000001"],
    "items": ["4.02,9.01", "5.02,7.01", "", "4.01", "4.02"],
    "primaryDocument": ["a.htm", "b.htm", "q.htm", "c.htm", "old.htm"],
}}}


def _fact(val, filed, form="10-K", accn=None, start="2024-01-01", end="2024-12-31"):
    return {"start": start, "end": end, "val": val, "filed": filed, "form": form, "accn": accn or f"acc-{filed}"}


FACTS = {"facts": {"us-gaap": {
    "Revenues": {"units": {"USD": [_fact(1000, "2025-02-01"), _fact(1000, "2026-02-01"),        # unchanged comparative
                                   _fact(1004, "2026-05-01", "10-Q")]}},                          # +0.4%: below threshold
    "NetIncomeLoss": {"units": {"USD": [_fact(100, "2025-02-01"), _fact(80, "2026-02-01", accn="acc-restate")]}},  # -20%
}}}


def test_8k_items_are_classified_and_filtered_by_date():
    ev = parse_8k(SUBM, 1, since=date(2024, 1, 1))
    assert [(e.code, e.severity) for e in ev] == [("4.02", "red"), ("5.02", "amber"), ("4.01", "red")]  # 9.01/7.01 ignored, 2020 too old
    assert ev[0].url == "https://www.sec.gov/Archives/edgar/data/1/000000126000003/a.htm"
    assert ev[0].accn == "0000001-26-000003" and "Non-reliance" in ev[0].title


def test_restatement_detector_flags_changes_above_half_a_percent():
    ev = restatements(FACTS, 1, since=date(2024, 1, 1))
    assert len(ev) == 1
    e = ev[0]
    assert (e.code, e.accn, e.severity, e.kind) == ("NetIncomeLoss", "acc-restate", "amber", "restatement")
    assert e.change == -0.2 and "restated by -20.0%" in e.title


def test_company_events_merges_newest_first():
    ev = company_events(SUBM, FACTS, 1, today=date(2026, 11, 21))
    assert [e.filed for e in ev] == sorted((e.filed for e in ev), reverse=True)
    assert {e.kind for e in ev} == {"8-K", "restatement"}


def test_data_quality_notes_keep_recent_red_items_and_big_restatements():
    ev = company_events(SUBM, FACTS, 1, today=date(2026, 11, 21))
    notes = event_notes(ev, today=date(2026, 11, 21))
    assert [n["field"] for n in notes] == ["event:8-K 4.02", "event:restatement NetIncomeLoss"]  # 5.02 amber; 4.01 > a year old
    notes = event_notes(ev, today=date(2026, 3, 1))
    assert {"event:8-K 4.01", "event:restatement NetIncomeLoss"} <= {n["field"] for n in notes}
    assert all(n["severity"] in ("warn", "info") for n in notes)


def test_events_endpoint_and_watchlist_red_flags():
    from fastapi.testclient import TestClient

    from app.main import app
    from tests.fakes import FakeMarketData, injected
    m = FakeMarketData(fundamentals=lambda t: 1 / 0, prices=lambda t: 1 / 0)
    m.events_value = {"T": [Event(filed=date(2026, 10, 1), kind="8-K", severity="red", code="4.02", title="8-K item 4.02: x",
                                  accn="a-1", url="https://www.sec.gov/x")]}
    with injected(app, m):
        r = TestClient(app).get("/api/companies/T/events")
    assert r.status_code == 200
    assert r.json()[0] | {"title": ""} == {"filed": "2026-10-01", "kind": "8-K", "severity": "red", "code": "4.02", "title": "",
                                           "accn": "a-1", "url": "https://www.sec.gov/x", "change": None}


def test_watch_row_carries_red_flags():
    from app.repositories.watchlists import WatchItemRecord
    from app.services.watchlists import Quote, RedFlag, WatchlistService
    flag = RedFlag(filed="2026-10-01", title="8-K item 4.02: Non-reliance", url="https://www.sec.gov/x")
    item = WatchItemRecord.model_construct(ticker="T", seen_filing=None, added_at="2026-01-01", last_snapshot_at=None, last_snapshot_value=None)
    row = WatchlistService._row(item, Quote(name="T", price=10, value=12, latest_filing=None, red_flags=(flag,)))
    assert row.red_flags == (flag,)
