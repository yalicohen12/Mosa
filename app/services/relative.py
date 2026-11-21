"""Relative-valuation service (ADR 019): multiples vs peers and own history, implied prices, the football field and
the DCF/RI blend. Peers and history are cached per ticker; only the blend depends on the request."""
import math
from dataclasses import dataclass

from app.core.cache import TTLCache
from app.core.errors import InvalidData, InvalidInput
from app.data import multiples
from app.data.errors import DataError, Unsupported
from app.data.models import PriceHistory
from app.engine import relative
from app.engine import residual_income as ri_eng
from app.engine.dcf import value
from app.engine.errors import Unsupported as EngineUnsupported
from app.engine.inputs import base_from_fundamentals, ttm_metrics
from app.engine.ri_defaults import ri_base_from_financials
from app.engine.schemas import Assumptions
from app.repositories.market_data import MarketData
from app.services.company_context import CTX_HARD_TTL, CTX_TTL, CompanyContextService, Ctx, Payload, ri_assumptions
from app.services.peers import PeerService, Resolved

Range = dict  # {low, mid, high} $/share


@dataclass
class _Cached:
    px: PriceHistory
    p_imp: dict
    h_imp: dict
    week52: tuple[float, float] | None
    payload: Payload


def _hist_key(k: str) -> str:
    return "ev_fcff" if k == "ev_fcf" else k


def _peers_payload(pr: Resolved, stats: dict) -> dict:
    return {"source": pr.source, "rows": pr.rows, "skipped": pr.skipped, "stats": stats}


def _week52(px: PriceHistory) -> tuple[float, float] | None:
    cutoff = px.last_date.replace(year=px.last_date.year - 1)
    yr = [b for b in px.bars if b.date >= cutoff]
    return (min(b.low for b in yr), max(b.high for b in yr)) if yr else None


def live_range(sv: dict, mid: float) -> Range:
    """DCF/RI low-mid-high around the user's live value. The default bear/bull spread is kept in proportion to the base
    (a value twice as high has a spread twice as wide); if the default base is not positive the spread is kept in dollars.
    With the default assumptions this returns exactly the default scenario values."""
    base = sv["base"]
    if base > 0:
        return {"low": mid * sv["bear"] / base, "mid": mid, "high": mid * sv["bull"] / base}
    return {"low": mid + sv["bear"] - base, "mid": mid, "high": mid + sv["bull"] - base}


def _not_ready(ctx: Ctx) -> Payload:
    """Unsupported payloads differ in which meta they carry (a foreign filer has no sector_model): copy what is there."""
    return {k: ctx.payload[k] for k in ("status", "reason", "ticker", "name", "sector_model") if k in ctx.payload}


class RelativeService:
    def __init__(self, market: MarketData, companies: CompanyContextService, peers: PeerService):
        self.market = market
        self.companies = companies
        self.peers = peers
        # per-ticker everything except the dcf_weight blend; set_peers invalidates the ticker
        self._cache: TTLCache[str, _Cached] = TTLCache("relative_context", maxsize=64, soft_ttl=CTX_TTL, hard_ttl=CTX_HARD_TTL)

    def invalidate(self, ticker: str) -> None:
        self._cache.invalidate(ticker.upper())

    def clear(self) -> None:
        self._cache.clear()

    def view(self, ticker: str, dcf_weight: float) -> Payload:
        """Defaults only: the DCF side is the default bear/base/bull scenario values."""
        t = ticker.upper()
        ctx = self.companies.get(t)  # also gives the unsupported-sector payload and the DCF scenario values
        if ctx.payload["status"] != "ready":
            return _not_ready(ctx)
        sv = ctx.payload["scenario_values"]
        return self._respond(t, ctx.is_ri, {"low": sv["bear"], "mid": sv["base"], "high": sv["bull"]}, dcf_weight, "defaults")

    def live(self, ticker: str, assumptions: Assumptions | ri_eng.RIAssumptions, dcf_weight: float) -> Payload:
        """Same view, with the DCF (or RI) side valued from the user's live assumptions; one valuation per request."""
        t = ticker.upper()
        ctx = self.companies.get(t)
        if ctx.payload["status"] != "ready":
            return _not_ready(ctx)
        if ctx.is_ri:
            mid = ri_eng.ri_value(ctx.base, ri_assumptions(assumptions), reverse=False).value_per_share
        else:
            if not isinstance(assumptions, Assumptions):
                raise InvalidInput("DCF company: send DCF assumptions")
            mid = value(ctx.base, assumptions, reverse=False).value_per_share
        if mid is None or not math.isfinite(mid):
            raise InvalidInput("these assumptions do not produce a finite value")
        return self._respond(t, ctx.is_ri, live_range(ctx.payload["scenario_values"], mid), dcf_weight, "live")

    # ---- peers (the relative view's comparison set)

    def peers_view(self, ticker: str) -> Payload:
        t = ticker.upper()
        model = "residual_income" if self.companies.get(t).is_ri else "fcff"
        r = self.peers.resolve(t, model)
        return {"source": r.source, "tickers": [x["ticker"] for x in r.rows], "skipped": r.skipped, "override": self.peers.get_override(t)}

    def set_peers(self, ticker: str, tickers: list[str] | None) -> Payload:
        t = ticker.upper()
        self.companies.get(t)  # unknown ticker -> data error (404) before anything is written
        saved = self.peers.set_override(t, tickers)
        self.invalidate(t)
        return {"source": "custom" if saved else "default", "override": saved}

    # ---- internals

    def _respond(self, t: str, ri: bool, dcf: Range, dcf_weight: float, source: str) -> Payload:
        d = self._cached(t, ri)
        rel = d.payload["relative_value"]
        bl = relative.blend(dcf, rel, dcf_weight)
        ff = (relative.football_field(dcf, d.p_imp, d.h_imp, d.week52, d.px.last_price, bl, relative.FIN_MULTIPLES, "Residual income (bear-bull)")
              if ri else relative.football_field(dcf, d.p_imp, d.h_imp, d.week52, d.px.last_price, bl))
        return {"status": "ready", **d.payload, "dcf": dcf, "dcf_source": source, "football_field": ff,
                "blended": {**bl, "dcf_weight": bl["dcf_weight"], "relative": rel}}

    def _cached(self, t: str, ri: bool) -> _Cached:
        try:
            return self._cache.get(t, lambda: self._build_ri(t) if ri else self._build(t))
        except DataError:
            raise  # data errors (incl. Unsupported, also a ValueError) keep their 404/503 mapping
        except EngineUnsupported as e:  # raised by the engine (no revenue / shares): same 404 'unsupported' as the data layer's
            raise Unsupported(e.message) from e
        except ValueError as e:  # unusable data is a 422
            raise InvalidData(str(e)) from e

    def _build(self, ticker: str) -> _Cached:
        f = self.market.fundamentals(ticker)
        px = self.market.prices(ticker)
        base = base_from_fundamentals(f, px.last_price, px.splits, px.market_cap)
        metrics = ttm_metrics(f)
        cur = relative.current_multiples(metrics, base, px.last_price)
        pr = self.peers.resolve(ticker)
        pst = relative.peer_stats(pr.rows)
        series = [{"date": p.date.isoformat(), **{k: getattr(p, _hist_key(k)) for k in relative.MULTIPLES}} for p in multiples.historical_multiples(f, px)]
        hst = relative.history_stats(series, cur)
        p_imp, h_imp = relative.implied_all(pst, metrics, base), relative.implied_all(hst, metrics, base)
        return _Cached(px, p_imp, h_imp, _week52(px),
                       {"ticker": ticker, "price": px.last_price, "as_of": px.last_date.isoformat(), "metrics": metrics, "multiples": cur,
                        "peers": _peers_payload(pr, pst), "history": {"series": series, "stats": hst},
                        "implied": {"peers": p_imp, "history": h_imp}, "relative_value": relative.composite(p_imp),
                        "warnings": list(base.warnings)})

    def _build_ri(self, ticker: str) -> _Cached:
        f = self.market.fundamentals(ticker)
        px = self.market.prices(ticker)
        if f.financials is None:
            raise ValueError("no financials block for a residual-income company")
        base = ri_base_from_financials(f.financials, px.last_price, px.splits, f.shares_outstanding)
        metrics = relative.fin_metrics(f.financials, base)
        cur = relative.fin_multiples(metrics, px.last_price)
        pr = self.peers.resolve(ticker, "residual_income")
        K = relative.FIN_MULTIPLES
        pst = relative.peer_stats(pr.rows, K)
        series = relative.fin_history(f.financials, px, f.fiscal_year_end_month)
        hst = relative.history_stats(series, cur, K, min_n=5)  # annual points only: ~10 max, so a lower floor than the quarterly 8
        p_imp, h_imp = relative.fin_implied(pst, metrics), relative.fin_implied(hst, metrics)
        return _Cached(px, p_imp, h_imp, _week52(px),
                       {"ticker": ticker, "price": px.last_price, "as_of": px.last_date.isoformat(), "metrics": metrics, "multiples": cur,
                        "peers": _peers_payload(pr, pst), "history": {"series": series, "stats": hst},
                        "implied": {"peers": p_imp, "history": h_imp}, "relative_value": relative.composite(p_imp, relative.FIN_CORE),
                        "warnings": list(base.warnings)})
