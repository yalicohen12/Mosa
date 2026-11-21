"""Ticker search service (ADR 019): exact ticker first, then ticker-prefix or name-substring matches."""
from app.repositories.market_data import MarketData


class TickerService:
    def __init__(self, market: MarketData):
        self.market = market

    def search(self, q: str, limit: int) -> list[dict[str, str]]:
        ql = q.lower()
        rows = self.market.tickers()
        exact = [r for r in rows if r["ticker"].lower() == ql]
        rest = [r for r in rows if r not in exact and (r["ticker"].lower().startswith(ql) or ql in r["name"].lower())]
        return (exact + rest)[:limit]
