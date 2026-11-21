"""Watchlist service (ADR 019): which watched companies are cheap now, which have filed since you last looked, and how many
saved theses are kept current. No FastAPI, no SQL.

Rules:
- new_filing: the company's latest filing is newer than both the filing the user last marked as seen (set on add) and
  their latest snapshot of it. Saving a snapshot after the filing counts as having looked.
- Theses kept current (plan 01, north star): among watched tickers with a snapshot, those whose latest snapshot is on or
  after the latest filing, or whose latest filing is under 30 days old (grace window).
- A company whose data can't be loaded still shows as a row with an error, so one bad ticker never hides the list."""
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Protocol

from app.repositories.watchlists import WatchItemRecord

MAX_ITEMS = 200
GRACE = timedelta(days=30)


@dataclass(frozen=True)
class Quote:
    name: str | None
    price: float | None
    value: float | None        # Mosa's scenario-weighted value per share from today's defaults
    latest_filing: str | None  # ISO date of the latest 10-K/10-Q used
    red_flags: tuple["RedFlag", ...] = ()  # red 8-K items filed in the last year (#102)


@dataclass(frozen=True)
class RedFlag:
    filed: str
    title: str
    url: str


class Quoter(Protocol):
    def quote(self, ticker: str) -> Quote: ...


class QuoteError(Exception):
    def __init__(self, code: str, message: str, not_found: bool = False) -> None:
        super().__init__(message)
        self.code, self.message, self.not_found = code, message, not_found


class WatchStore(Protocol):
    def default_id(self, user_id: str, created_at: str) -> str: ...
    def add(self, watchlist_id: str, ticker: str, seen_filing: str | None, added_at: str) -> bool: ...
    def remove(self, watchlist_id: str, ticker: str) -> bool: ...
    def set_seen(self, watchlist_id: str, ticker: str, seen_filing: str | None) -> bool: ...
    def count(self, watchlist_id: str) -> int: ...
    def items(self, watchlist_id: str, user_id: str) -> list[WatchItemRecord]: ...


class NotWatched(Exception):
    pass


class ListFull(Exception):
    pass


@dataclass(frozen=True)
class WatchRow:
    ticker: str
    name: str | None
    price: float | None
    value: float | None
    margin_of_safety: float | None
    latest_filing: str | None
    seen_filing: str | None
    new_filing: bool
    added_at: str
    last_snapshot_at: str | None
    last_snapshot_value: float | None
    error: str | None = None
    red_flags: tuple[RedFlag, ...] = ()


@dataclass(frozen=True)
class Watchlist:
    rows: list[WatchRow]
    theses: int          # watched tickers with at least one snapshot
    kept_current: int    # of those, how many are current (see module doc)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def _day(iso: str | None) -> date | None:
    return date.fromisoformat(iso[:10]) if iso else None


class WatchlistService:
    def __init__(self, store: WatchStore, quoter: Quoter, clock: Callable[[], str] = _now) -> None:
        self._store, self._quoter, self._clock = store, quoter, clock

    def _list(self, user_id: str) -> str:
        return self._store.default_id(user_id, self._clock())

    def add(self, ticker: str, user_id: str = "local") -> WatchRow:
        """Idempotent; raises QuoteError for an unknown or unloadable company so junk never lands on the list."""
        t = ticker.upper()
        q = self._quoter.quote(t)
        wl = self._list(user_id)
        if self._store.count(wl) >= MAX_ITEMS and t not in {i.ticker for i in self._store.items(wl, user_id)}:
            raise ListFull(f"the watchlist holds at most {MAX_ITEMS} companies")
        self._store.add(wl, t, q.latest_filing, self._clock())
        return self._row(next(i for i in self._store.items(wl, user_id) if i.ticker == t), q)

    def remove(self, ticker: str, user_id: str = "local") -> None:
        if not self._store.remove(self._list(user_id), ticker.upper()):
            raise NotWatched(ticker)

    def mark_seen(self, ticker: str, user_id: str = "local") -> WatchRow:
        t = ticker.upper()
        wl = self._list(user_id)
        item = next((i for i in self._store.items(wl, user_id) if i.ticker == t), None)
        if item is None:
            raise NotWatched(ticker)
        q = self._quoter.quote(t)
        self._store.set_seen(wl, t, q.latest_filing)
        return self._row(item.model_copy(update={"seen_filing": q.latest_filing}), q)

    def get(self, user_id: str = "local") -> Watchlist:
        rows = []
        for item in self._store.items(self._list(user_id), user_id):
            try:
                rows.append(self._row(item, self._quoter.quote(item.ticker)))
            except QuoteError as e:
                rows.append(self._row(item, Quote(None, None, None, None), error=e.message))
        today = _day(self._clock())
        theses = [r for r in rows if r.last_snapshot_at]
        current = [r for r in theses if r.latest_filing is None or _day(r.last_snapshot_at) >= _day(r.latest_filing)
                   or (today is not None and today - _day(r.latest_filing) < GRACE)]
        return Watchlist(rows=rows, theses=len(theses), kept_current=len(current))

    @staticmethod
    def _row(item: WatchItemRecord, q: Quote, error: str | None = None) -> WatchRow:
        mos = 1 - q.price / q.value if q.price and q.value and q.value > 0 else None
        latest = _day(q.latest_filing)
        looked = max((d for d in (_day(item.seen_filing), _day(item.last_snapshot_at)) if d), default=None)
        return WatchRow(ticker=item.ticker, name=q.name, price=q.price, value=q.value, margin_of_safety=mos,
                        latest_filing=q.latest_filing, seen_filing=item.seen_filing,
                        new_filing=bool(latest and looked and latest > looked), added_at=item.added_at,
                        last_snapshot_at=item.last_snapshot_at, last_snapshot_value=item.last_snapshot_value, error=error,
                        red_flags=q.red_flags)
