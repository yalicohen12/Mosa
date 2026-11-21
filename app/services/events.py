"""Company filing events (#102): 8-K red/amber items and restated values, newest first. No FastAPI, no I/O of its own."""
from dataclasses import dataclass
from datetime import date, timedelta

from app.repositories.market_data import MarketData

RECENT = timedelta(days=365)


@dataclass(frozen=True)
class EventRow:
    filed: str
    kind: str
    severity: str
    code: str
    title: str
    accn: str
    url: str
    change: float | None


class EventsService:
    def __init__(self, market: MarketData) -> None:
        self.market = market

    def list(self, ticker: str) -> list[EventRow]:
        return [EventRow(filed=e.filed.isoformat(), kind=e.kind, severity=e.severity, code=e.code, title=e.title, accn=e.accn,
                         url=e.url, change=e.change) for e in self.market.events(ticker.upper())]

    def recent_red(self, ticker: str, today: date | None = None) -> list[EventRow]:
        cut = ((today or date.today()) - RECENT).isoformat()
        return [e for e in self.list(ticker) if e.severity == "red" and e.filed >= cut]
