"""Relative valuation endpoints. Thin: gathers data, calls app.engine.relative."""
import math

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.api.deps import Companies
from app.api.errors import ApiError
from app.core.cache import TTLCache
from app.data import multiples, peers, prices, service
from app.engine import relative
from app.engine import residual_income as ri_eng
from app.engine.dcf import value
from app.engine.schemas import Assumptions
from app.engine.ri_defaults import ri_base_from_financials
from app.engine.inputs import base_from_fundamentals, ttm_metrics
from app.services.company_context import CTX_HARD_TTL, CTX_TTL, ri_assumptions

router = APIRouter(prefix="/api")
# per-ticker everything except the dcf_weight blend; PUT peers invalidates the ticker
_cache: TTLCache[str, dict] = TTLCache("relative_context", maxsize=64, soft_ttl=CTX_TTL, hard_ttl=CTX_HARD_TTL)


class PeersBody(BaseModel):
    tickers: list[str] | None = Field(default=None, max_length=50)  # None/[] -> reset to default; the store keeps at most 15


def _hist_key(k: str) -> str:
    return "ev_fcff" if k == "ev_fcf" else k


def _build(ticker: str) -> dict:
    f = service.get_fundamentals(ticker)
    px = prices.get_prices(ticker)
    base = base_from_fundamentals(f, px.last_price, px.splits, px.market_cap)
    metrics = ttm_metrics(f)
    cur = relative.current_multiples(metrics, base, px.last_price)
    pr = peers.resolve(ticker)
    pst = relative.peer_stats(pr["rows"])
    series = [{"date": p.date.isoformat(), **{k: getattr(p, _hist_key(k)) for k in relative.MULTIPLES}} for p in multiples.historical_multiples(f, px)]
    hst = relative.history_stats(series, cur)
    p_imp, h_imp = relative.implied_all(pst, metrics, base), relative.implied_all(hst, metrics, base)
    cutoff = px.last_date.replace(year=px.last_date.year - 1)
    yr = [b for b in px.bars if b.date >= cutoff]
    return {"base": base, "px": px, "metrics": metrics, "p_imp": p_imp, "h_imp": h_imp, "week52": (min(b.low for b in yr), max(b.high for b in yr)) if yr else None,
            "payload": {"ticker": ticker, "price": px.last_price, "as_of": px.last_date.isoformat(), "metrics": metrics, "multiples": cur,
                        "peers": {**pr, "stats": pst}, "history": {"series": series, "stats": hst},
                        "implied": {"peers": p_imp, "history": h_imp}, "relative_value": relative.composite(p_imp),
                        "warnings": list(base.warnings)}}


def _build_ri(ticker: str) -> dict:
    f = service.get_fundamentals(ticker)
    px = prices.get_prices(ticker)
    if f.financials is None:
        raise ValueError("no financials block for a residual-income company")
    base = ri_base_from_financials(f.financials, px.last_price, px.splits, f.shares_outstanding)
    metrics = relative.fin_metrics(f.financials, base)
    cur = relative.fin_multiples(metrics, px.last_price)
    pr = peers.resolve(ticker, "residual_income")
    K = relative.FIN_MULTIPLES
    pst = relative.peer_stats(pr["rows"], K)
    series = relative.fin_history(f.financials, px, f.fiscal_year_end_month)
    hst = relative.history_stats(series, cur, K, min_n=5)  # annual points only: ~10 max, so a lower floor than the quarterly 8
    p_imp, h_imp = relative.fin_implied(pst, metrics), relative.fin_implied(hst, metrics)
    cutoff = px.last_date.replace(year=px.last_date.year - 1)
    yr = [b for b in px.bars if b.date >= cutoff]
    return {"px": px, "p_imp": p_imp, "h_imp": h_imp, "week52": (min(b.low for b in yr), max(b.high for b in yr)) if yr else None,
            "payload": {"ticker": ticker, "price": px.last_price, "as_of": px.last_date.isoformat(), "metrics": metrics, "multiples": cur,
                        "peers": {**pr, "stats": pst}, "history": {"series": series, "stats": hst},
                        "implied": {"peers": p_imp, "history": h_imp}, "relative_value": relative.composite(p_imp, relative.FIN_CORE),
                        "warnings": list(base.warnings)}}


class RelativeRequest(BaseModel):
    """The user's live assumptions (either model's) and the DCF/RI weight of the blend."""
    assumptions: Assumptions | ri_eng.RIAssumptions
    dcf_weight: float = Field(0.5, ge=0, le=1)


def _cached(t: str, ri: bool) -> dict:
    try:
        return _cache.get(t, lambda: (_build_ri if ri else _build)(t))
    except ValueError as e:  # data errors propagate to the global handler (404/503)
        raise ApiError(422, "invalid_data", str(e)) from e


def live_range(sv: dict, mid: float) -> dict:
    """DCF/RI low-mid-high around the user's live value. The default bear/bull spread is kept in proportion to the base
    (a value twice as high has a spread twice as wide); if the default base is not positive the spread is kept in dollars.
    With the default assumptions this returns exactly the default scenario values."""
    base = sv["base"]
    if base > 0:
        return {"low": mid * sv["bear"] / base, "mid": mid, "high": mid * sv["bull"] / base}
    return {"low": mid + sv["bear"] - base, "mid": mid, "high": mid + sv["bull"] - base}


def _respond(t: str, ctx, ri: bool, dcf: dict, dcf_weight: float, source: str) -> dict:
    d = _cached(t, ri)
    rel = d["payload"]["relative_value"]
    bl = relative.blend(dcf, rel, dcf_weight)
    ff = (relative.football_field(dcf, d["p_imp"], d["h_imp"], d["week52"], d["px"].last_price, bl, relative.FIN_MULTIPLES, "Residual income (bear-bull)")
          if ri else relative.football_field(dcf, d["p_imp"], d["h_imp"], d["week52"], d["px"].last_price, bl))
    return {"status": "ready", **d["payload"], "dcf": dcf, "dcf_source": source, "football_field": ff,
            "blended": {**bl, "dcf_weight": bl["dcf_weight"], "relative": rel}}


def _not_ready(ctx) -> dict:
    return {k: ctx.payload[k] for k in ("status", "reason", "ticker", "name", "sector_model")}


@router.get("/companies/{ticker}/relative")
def relative_view(ticker: str, companies: Companies, dcf_weight: float = Query(0.5, ge=0, le=1)):
    """Defaults only: the DCF side is the default bear/base/bull scenario values. POST uses the user's live assumptions."""
    t = ticker.upper()
    ctx = companies.get(t)  # also gives the unsupported-sector payload and the DCF scenario values
    if ctx.payload["status"] != "ready":
        return _not_ready(ctx)
    ri = ctx.payload.get("model") == "ri"  # financials: P/E, P/B, P/TBV; dcf_weight is the residual-income weight
    sv = ctx.payload["scenario_values"]
    return _respond(t, ctx, ri, {"low": sv["bear"], "mid": sv["base"], "high": sv["bull"]}, dcf_weight, "defaults")


@router.post("/companies/{ticker}/relative")
def relative_live(ticker: str, req: RelativeRequest, companies: Companies):
    """Same view, with the DCF (or RI) side valued from the user's live assumptions. Peers and history stay cached;
    only one valuation runs per request."""
    t = ticker.upper()
    ctx = companies.get(t)
    if ctx.payload["status"] != "ready":
        return _not_ready(ctx)
    ri = ctx.payload.get("model") == "ri"
    if ri:
        mid = ri_eng.ri_value(ctx.base, ri_assumptions(req.assumptions), reverse=False).value_per_share
    else:
        if not isinstance(req.assumptions, Assumptions):
            raise ApiError(422, "invalid_input", "DCF company: send DCF assumptions")
        mid = value(ctx.base, req.assumptions, reverse=False).value_per_share
    if mid is None or not math.isfinite(mid):
        raise ApiError(422, "invalid_input", "these assumptions do not produce a finite value")
    return _respond(t, ctx, ri, live_range(ctx.payload["scenario_values"], mid), req.dcf_weight, "live")


@router.get("/companies/{ticker}/peers")
def get_peers(ticker: str, companies: Companies):
    t = ticker.upper()
    model = "residual_income" if companies.get(t).is_ri else "fcff"
    r = peers.resolve(t, model)
    return {"source": r["source"], "tickers": [x["ticker"] for x in r["rows"]], "skipped": r["skipped"], "override": peers.get_override(t)}


@router.put("/companies/{ticker}/peers")
def put_peers(ticker: str, body: PeersBody, companies: Companies):
    t = ticker.upper()
    companies.get(t)  # unknown ticker -> 404 before anything is written to peers.json
    try:
        saved = peers.set_override(t, body.tickers)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    _cache.invalidate(t)
    return {"source": "custom" if saved else "default", "override": saved}
