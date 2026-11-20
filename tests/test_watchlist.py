import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories.snapshots import SnapshotRecord, SnapshotRepository
from app.repositories.watchlists import WatchlistRepository
from app.services.watchlists import ListFull, NotWatched, Quote, QuoteError, WatchlistService
from tests.engine.test_dcf_golden import A
from tests.test_api import fake_data  # noqa: F401  (autouse fixture: fake fundamentals, prices and macro)

client = TestClient(app)


class FakeQuoter:
    def __init__(self) -> None:
        self.filing = {"AAPL": "2026-08-01", "MSFT": "2026-07-30"}

    def quote(self, ticker: str) -> Quote:
        if ticker == "BAD":
            raise QuoteError("ticker_not_found", "no such ticker", not_found=True)
        if ticker == "DOWN":
            raise QuoteError("edgar_unavailable", "EDGAR down")
        return Quote(name=f"{ticker} Inc", price=80.0, value=100.0, latest_filing=self.filing.get(ticker))


def _svc(today: str = "2026-11-21T00:00:00.000+00:00") -> tuple[WatchlistService, FakeQuoter]:
    q = FakeQuoter()
    return WatchlistService(WatchlistRepository(), q, clock=lambda: today), q


def _snap(ticker: str, at: str, value: float = 120.0) -> None:
    SnapshotRepository().add(SnapshotRecord(id=f"{ticker}{at}", ticker=ticker, assumptions=A(), assumptions_version=1, data_version="d",
                                            engine_version="e", value_per_share=value, inputs_digest={}, created_at=at))


def test_add_is_idempotent_and_rows_carry_value_and_mos():
    svc, _ = _svc()
    r = svc.add("aapl")
    assert (r.ticker, r.price, r.value, r.margin_of_safety, r.seen_filing, r.new_filing) == ("AAPL", 80.0, 100.0, pytest.approx(0.2), "2026-08-01", False)
    svc.add("AAPL")
    svc.add("MSFT")
    assert [x.ticker for x in svc.get().rows] == ["AAPL", "MSFT"]


def test_unknown_ticker_is_rejected_and_unloadable_rows_still_show():
    svc, q = _svc()
    with pytest.raises(QuoteError):
        svc.add("BAD")
    svc.add("AAPL")
    q.quote = lambda t: (_ for _ in ()).throw(QuoteError("edgar_unavailable", "EDGAR down"))  # type: ignore[method-assign]
    [row] = svc.get().rows
    assert row.ticker == "AAPL" and row.error == "EDGAR down" and row.price is None


def test_new_filing_badge_and_mark_seen():
    svc, q = _svc()
    svc.add("AAPL")
    q.filing["AAPL"] = "2026-11-01"           # a 10-Q lands after the add
    assert svc.get().rows[0].new_filing
    assert not svc.mark_seen("AAPL").new_filing
    assert not svc.get().rows[0].new_filing and svc.get().rows[0].seen_filing == "2026-11-01"
    q.filing["AAPL"] = "2026-11-15"
    _snap("AAPL", "2026-11-16T09:00:00.000+00:00")  # re-checked after the filing: counts as looked
    assert not svc.get().rows[0].new_filing
    with pytest.raises(NotWatched):
        svc.mark_seen("MSFT")


def test_theses_kept_current():
    svc, q = _svc(today="2026-11-21T00:00:00.000+00:00")
    for t in ("AAPL", "MSFT", "KO"):
        svc.add(t)
    q.filing.update({"AAPL": "2026-08-01", "MSFT": "2026-11-10", "KO": "2026-08-01"})
    _snap("AAPL", "2026-09-01T00:00:00.000+00:00")  # after the filing -> current
    _snap("KO", "2026-07-01T00:00:00.000+00:00")    # before a filing 112 days old -> stale
    _snap("MSFT", "2026-07-01T00:00:00.000+00:00")  # before a filing 11 days old -> grace window
    w = svc.get()
    assert (w.theses, w.kept_current) == (3, 2)
    assert {r.ticker: r.last_snapshot_value for r in w.rows}["AAPL"] == 120.0


def test_remove_and_cap(monkeypatch):
    svc, _ = _svc()
    svc.add("AAPL")
    svc.remove("aapl")
    assert svc.get().rows == []
    with pytest.raises(NotWatched):
        svc.remove("AAPL")
    monkeypatch.setattr("app.services.watchlists.MAX_ITEMS", 1)
    svc.add("AAPL")
    svc.add("AAPL")  # already on the list: still fine at the cap
    with pytest.raises(ListFull):
        svc.add("MSFT")


def test_api_flow():
    r = client.put("/api/watchlist/t")
    assert r.status_code == 200
    row = r.json()
    assert row["ticker"] == "T" and row["price"] == 60.0 and row["value"] > 0 and row["latest_filing"]
    w = client.get("/api/watchlist").json()
    assert [x["ticker"] for x in w["rows"]] == ["T"] and (w["theses"], w["kept_current"]) == (0, 0)
    assert client.post("/api/watchlist/T/seen").status_code == 200
    assert client.put("/api/watchlist/NOPE").status_code == 404
    assert client.delete("/api/watchlist/T").status_code == 204
    assert client.delete("/api/watchlist/T").status_code == 404
    assert client.post("/api/watchlist/T/seen").status_code == 404
