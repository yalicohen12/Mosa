"""Market rates for display and cross-checks (#109); the controller's only path to the rates repository."""
from app.data.models import RatePoint
from app.repositories.market_data import MarketData


class MarketRatesService:
    def __init__(self, market: MarketData):
        self.market = market

    def current(self) -> dict[str, object]:
        r = self.market.rates()

        def pt(p: RatePoint | None) -> dict[str, object] | None:  # JSON shape of MarketRates
            return None if p is None else {"value": p.value, "as_of": p.as_of.isoformat(), "source": p.source}
        return {"curve": {k: pt(v) for k, v in r.curve.items()}, "breakeven_10y": pt(r.breakeven_10y),
                "baa_spread": pt(r.baa_spread), "notes": [f.message or f.code for f in r.flags]}
