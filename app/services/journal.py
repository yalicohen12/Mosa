"""Decision journal service (#116, ADR 019): rules for theses, their resolution and the calibration report. No FastAPI, no SQL.

A thesis is a plain-language claim, a probability that it holds, and a review date. The user marks the outcome. If the
entry carried a Monte Carlo P10-P90 band, the price on the review date (split-adjusted to the entry's share basis) is
checked against it automatically once the date has passed."""
import uuid
from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Protocol

from app.data.models import PriceHistory
from app.engine.calibration import CalibrationReport, band_hit, report, split_factor
from app.repositories.journal import JournalRecord


class EntryNotFound(Exception):
    pass


class InvalidEntry(ValueError):
    pass


class JournalStore(Protocol):
    def add(self, e: JournalRecord) -> JournalRecord: ...
    def get(self, entry_id: str, user_id: str = "local") -> JournalRecord | None: ...
    def list(self, user_id: str = "local", ticker: str | None = None) -> list[JournalRecord]: ...
    def update(self, e: JournalRecord) -> JournalRecord: ...
    def delete(self, entry_id: str, user_id: str = "local") -> bool: ...


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def close_on(h: PriceHistory, day: date) -> float | None:
    """Last close on or before `day` (weekends and holidays fall back to the prior session)."""
    best = None
    for b in h.bars:
        if b.date <= day:
            best = b.close
        else:
            break
    return best


class JournalService:
    def __init__(self, store: JournalStore, prices: Callable[[str], PriceHistory], clock: Callable[[], str] = _now,
                 new_id: Callable[[], str] = lambda: uuid.uuid4().hex) -> None:
        self._store, self._prices, self._clock, self._new_id = store, prices, clock, new_id

    def _today(self) -> date:
        return date.fromisoformat(self._clock()[:10])

    def create(self, ticker: str, thesis: str, probability: float, review_date: date, value: float | None = None,
               p10: float | None = None, p90: float | None = None, user_id: str = "local") -> JournalRecord:
        text = " ".join(thesis.split())
        if not 1 <= len(text) <= 500:
            raise InvalidEntry("thesis must be 1-500 characters")
        if not 0.0 <= probability <= 1.0:
            raise InvalidEntry("probability must be between 0 and 1")
        if review_date <= self._today():
            raise InvalidEntry("review date must be in the future")
        if (p10 is None) != (p90 is None) or (p10 is not None and p90 is not None and not 0 < p10 < p90):
            raise InvalidEntry("P10 and P90 must both be given, positive, with P10 below P90")
        h = self._prices(ticker.upper())
        return self._store.add(JournalRecord(id=self._new_id(), user_id=user_id, ticker=ticker.upper(), thesis=text,
                                             probability=probability, review_date=review_date.isoformat(),
                                             price_at_entry=h.last_price, value_at_entry=value, mc_p10=p10, mc_p90=p90,
                                             created_at=self._clock()))

    def _review_band(self, e: JournalRecord) -> JournalRecord:
        """Fill the band check once the review date has passed; a price outage leaves it for the next look."""
        if e.band_hit is not None or e.mc_p10 is None or e.mc_p90 is None or date.fromisoformat(e.review_date) > self._today():
            return e
        try:
            h = self._prices(e.ticker)
        except Exception:  # noqa: BLE001 - upstream down: try again on the next list
            return e
        day = date.fromisoformat(e.review_date)
        px = close_on(h, day)
        if px is None:
            return e
        adj = px * split_factor(h.splits, date.fromisoformat(e.created_at[:10]), day)  # back to the entry's share basis
        e = e.model_copy(update={"price_at_review": adj, "band_hit": band_hit(e.mc_p10, e.mc_p90, adj)})
        return self._store.update(e)

    def list(self, ticker: str | None = None, user_id: str = "local") -> list[JournalRecord]:
        return [self._review_band(e) for e in self._store.list(user_id, ticker.upper() if ticker else None)]

    def resolve(self, entry_id: str, outcome: bool | None, user_id: str = "local") -> JournalRecord:
        e = self._store.get(entry_id, user_id)
        if e is None:
            raise EntryNotFound(entry_id)
        e = e.model_copy(update={"outcome": outcome, "resolved_at": None if outcome is None else self._clock()})
        return self._review_band(self._store.update(e))

    def delete(self, entry_id: str, user_id: str = "local") -> None:
        if not self._store.delete(entry_id, user_id):
            raise EntryNotFound(entry_id)

    def report(self, user_id: str = "local") -> CalibrationReport:
        entries = self.list(user_id=user_id)
        pairs = [(e.probability, e.outcome) for e in entries if e.outcome is not None]
        hits = [e.band_hit for e in entries if e.band_hit is not None]
        return report(pairs, hits)
