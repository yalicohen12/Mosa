"""Thin API layer: fetch data, call the engine, return JSON. No valuation math here."""
import math
import time
from dataclasses import dataclass, field

import numpy as np
from fastapi import APIRouter, HTTPException, Query

from app.data import beta as beta_mod
from app.data import edgar, macro as macro_mod, prices, service
from app.data.industry_map import industry_row
from app.data.normalize import unsupported_reason
from app.data.errors import DataError, EdgarUnavailable, InsufficientHistory, NoFinancials, PriceUnavailable, TickerNotFound, Unsupported
from app.engine.dcf import value
from app.engine.defaults import MacroInputs, derive_assumptions, scenarios
from app.engine.inputs import BaseInputs, base_from_fundamentals
from app.engine import montecarlo
from app.api import ri as ri_api
from app.api.errors import ApiError, from_data_error
from app.engine import residual_income as ri_eng, ri_montecarlo
from app.engine.schemas import (LIMITS, MIN_SPREAD, Assumptions, MCConfig, MCRequest, MCResult, ScenarioSet, SensitivityGrid, SensitivityRequest,
                                ValuationRequest, ValuationResult)
from app.engine.sensitivity import sensitivity

router = APIRouter(prefix="/api")


class ValuationRequest(ValuationRequest):  # accepts either model's assumptions; "model" is implied by the company (ponytail: no explicit discriminator)
    assumptions: Assumptions | ri_eng.RIAssumptions


class SensitivityRequest(SensitivityRequest):
    assumptions: Assumptions | ri_eng.RIAssumptions


class MCRequest(MCRequest):
    assumptions: Assumptions | ri_eng.RIAssumptions
CTX_TTL = 3600  # seconds
BLEND = {"bear": 0.25, "base": 0.50, "bull": 0.25}


@dataclass
class Ctx:
    base: object  # BaseInputs (fcff) or RIBase (financials)
    payload: dict
    made: float = field(default_factory=time.time)


_ctx: dict[str, Ctx] = {}  # ponytail: in-process cache, single user


def _http(e: DataError) -> HTTPException:
    return from_data_error(e)


def _unsupported(ticker: str, reason: str, **meta) -> Ctx:
    return Ctx(BaseInputs(1, 0, 0, 0, 0, 0, 0, 1), {"status": "unsupported", "reason": reason, "ticker": ticker.upper(), **meta})


def reliability(p: dict) -> dict:
    """level: ok | low (a critical data_quality flag, a missing core input, a non-positive base or unordered scenarios) |
    unusable (a non-finite scenario value, or base <= 0 for a profitable company: 'not meaningful'). Numbers are never altered."""
    sv, reasons, level = p["scenario_values"], [], "ok"
    crit = [d["msg"] for d in p["data_quality"] if d["severity"] == "critical"]
    if crit:
        level, reasons = "low", [f"critical input: {m}" for m in crit]
    vals = [sv.get(k) for k in ("bear", "base", "bull")]
    if any(v is None or not math.isfinite(v) for v in vals):
        return {"level": "unusable", "reasons": reasons + ["a scenario value is not finite"]}
    if sv["base"] <= 0:
        last = (p.get("history") or [{}])[-1]
        profitable = (last.get("ebit_margin") or last.get("roe") or 0) > 0
        if profitable:
            return {"level": "unusable", "reasons": reasons + ["base value <= 0 for a profitable company: not meaningful (check inputs, model fit)"]}
        level = "low"
        reasons.append("base value <= 0 (loss-making company)")
    if not vals[0] <= vals[1] <= vals[2]:
        level = "low"
        reasons.append("scenario values not ordered bear <= base <= bull")
    return {"level": level, "reasons": reasons}


def _build(ticker: str) -> Ctx:
    try:
        f = service.get_fundamentals(ticker)
    except NoFinancials as e:  # no us-gaap facts: foreign private issuer (IFRS / 20-F)
        try:
            name = edgar.resolve_ticker(ticker.upper())[1]
        except DataError:
            name = ""
        return _unsupported(ticker, "Foreign private issuer: files IFRS (20-F/40-F), not supported", name=name)
    try:
        return _build_ready(ticker, f)
    except Unsupported as e:
        return _unsupported(ticker, f"Insufficient US-GAAP data: {e.message}", name=f.name)


def _build_ready(ticker: str, f) -> Ctx:
    ctx = _build_inner(ticker, f)
    if ctx.payload["status"] == "ready":
        ctx.payload["reliability"] = reliability(ctx.payload)
    return ctx


def _build_inner(ticker: str, f) -> Ctx:
    px = prices.get_prices(ticker)
    meta = {"ticker": f.ticker, "name": f.name, "sector": px.sector, "industry": px.industry, "sector_model": f.sector_model,
            "as_of": px.last_date.isoformat(), "price": px.last_price, "sic": f.sic,
            "latest_filing": f.latest_filing.isoformat() if f.latest_filing else None}
    if f.sector_model != "fcff" and f.sector_model != "residual_income":
        return Ctx(BaseInputs(1, 0, 0, 0, 0, 0, 0, 1), {"status": "unsupported", "reason": unsupported_reason(f.sic), **meta})
    ri = f.sector_model == "residual_income"
    base = None if ri else base_from_fundamentals(f, px.last_price, px.splits, px.market_cap)
    dq = [{"field": x.field or x.code, "severity": x.severity, "msg": x.message or x.code} for x in f.quality.flags
          if x.severity in ("warn", "critical") and not x.code.startswith(("quarter_gap", "tag_fallback"))
          and not (x.code == "sector_unsupported" and f.sector_model == "residual_income")]
    ind = None
    try:
        mc = macro_mod.get_macro()
        ind = industry_row(mc.industry, px.industry, f.sic)
        rf, erp = mc.rf_10y, mc.erp
        dq += [{"field": x.code, "severity": x.severity, "msg": x.message or x.code} for x in mc.flags]
    except DataError:
        rf, erp = 0.045, 0.045
        dq.append({"field": "risk_free", "severity": "warn", "msg": "FRED unavailable; using 4.5% risk-free"})
    try:
        b = beta_mod.compute_beta(ticker).adjusted
    except (InsufficientHistory, DataError):
        b = None
    macro = MacroInputs(risk_free=rf, erp=erp, beta_adjusted=b)
    if ind and not ri:  # financials: unlevered beta x D/E is meaningless and the RI model has its own inputs
        macro.industry_beta, macro.industry_ev_ebitda = ind.unlevered_beta, ind.ev_ebitda
        raw = ind.ev_ebitda
        dq.append({"field": "industry", "severity": "info", "msg": f"Damodaran industry: {ind.name} (unlevered beta {ind.unlevered_beta}"
                   + (f", EV/EBITDA {raw:.1f}x" + (f" clamped to {min(max(raw, 6), 25):g}x" if not 6 <= raw <= 25 else "") if raw else "") + ")"})
    if ri:
        weekly = [[x.date.isoformat(), round(x.close, 2)] for x in px.bars[::5][-262:]]
        rbase, payload = ri_api.build(f, px, macro, meta, dq, weekly)
        return Ctx(rbase, payload)
    a, prov, ddq, anchors = derive_assumptions(f, macro, base)
    sc = scenarios(a, anchors)
    sv = {k: value(base, getattr(sc, k), reverse=False).value_per_share for k in BLEND}
    sv["blended"] = sum(sv[k] * w for k, w in BLEND.items())
    weekly = [[b.date.isoformat(), round(b.close, 2)] for b in px.bars[::5][-262:]]  # ~5y of weekly closes
    hist = []
    for p in list(f.annual[-5:]) + ([f.ttm] if f.ttm else []):
        i, c = p.income, p.cashflow
        rev = i.revenue
        hist.append({"label": "TTM" if p is f.ttm else f"FY{p.period.fiscal_year}", "revenue": rev / 1e6 if rev else None,
                     "ebit_margin": i.ebit / rev if rev and i.ebit is not None else None,
                     "fcf": c.fcf / 1e6 if c.fcf is not None else None, "capex_pct": c.capex / rev if rev and c.capex is not None else None,
                     "da_pct": i.da / rev if rev and i.da is not None else None})
    payload = {"status": "ready", **meta, "price_history": weekly, "history": hist, "data_quality": dq + ddq,
               "default_assumptions": sc.model_dump(), "default_provenance": prov, "scenario_values": sv,
               "limits": {k: list(v) for k, v in LIMITS.items()}, "min_wacc_spread": MIN_SPREAD}
    return Ctx(base, payload)


def _get(ticker: str) -> Ctx:
    t = ticker.upper()
    c = _ctx.get(t)
    if c is None or time.time() - c.made > CTX_TTL:
        try:
            c = _ctx[t] = _build(t)
        except DataError as e:
            raise _http(e) from e
        except ValueError as e:  # e.g. no revenue / share count
            raise ApiError(422, "invalid_data", str(e)) from e
    return c


def _ri(a) -> ri_eng.RIAssumptions:
    if not isinstance(a, ri_eng.RIAssumptions):
        raise HTTPException(422, "residual-income company: send RI assumptions")
    return a


def _ready(ticker: str) -> Ctx:
    c = _get(ticker)
    if c.payload["status"] != "ready":
        raise ApiError(422, "unsupported", c.payload["reason"])
    return c


@router.get("/tickers/search")
def search(q: str = Query(min_length=1, max_length=40), limit: int = Query(10, ge=1, le=50)):
    ql = q.lower()
    try:
        rows = edgar.list_tickers()
    except EdgarUnavailable as e:
        raise _http(e) from e
    exact = [r for r in rows if r["ticker"].lower() == ql]
    rest = [r for r in rows if r not in exact and (r["ticker"].lower().startswith(ql) or ql in r["name"].lower())]
    return (exact + rest)[:limit]


@router.get("/companies/{ticker}")
def company(ticker: str):
    return _get(ticker).payload


@router.post("/companies/{ticker}/valuation", response_model=ValuationResult | ri_eng.RIResult)
def valuation(ticker: str, req: ValuationRequest, reverse: bool = True):
    c = _ready(ticker)
    if c.payload.get("model") == "ri":
        return ri_eng.ri_value(c.base, _ri(req.assumptions), reverse=reverse)
    return value(c.base, req.assumptions, reverse=reverse)


@router.post("/companies/{ticker}/sensitivity", response_model=SensitivityGrid)
def sens(ticker: str, req: SensitivityRequest):
    c = _ready(ticker)
    if c.payload.get("model") == "ri":
        return ri_eng.ri_sensitivity(c.base, _ri(req.assumptions), req.x, req.y)
    return sensitivity(c.base, req.assumptions, req.x, req.y)


@router.post("/companies/{ticker}/montecarlo/defaults", response_model=MCConfig)
def mc_defaults(ticker: str, req: ValuationRequest):
    """Default distributions + correlations centred on the given assumptions (to populate the editor)."""
    c = _ready(ticker)
    if c.payload.get("model") == "ri":
        return ri_montecarlo.default_config(_ri(req.assumptions))
    return montecarlo.default_config(req.assumptions)


@router.post("/companies/{ticker}/montecarlo", response_model=MCResult)
def mc(ticker: str, req: MCRequest):
    c = _ready(ticker)
    if c.payload.get("model") == "ri":
        req = req.model_copy(update={"assumptions": _ri(req.assumptions)})
    try:
        return montecarlo.run(c.base, req.assumptions, req.config, req.n, req.seed)
    except np.linalg.LinAlgError as e:
        raise HTTPException(422, "correlation matrix is not positive definite: reduce the correlations") from e
