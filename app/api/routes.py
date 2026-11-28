"""Company and valuation controller (ADR 019): request/response shapes and wiring only.

Rules live in CompanyContextService and ValuationService; domain and data errors become HTTP in app/api/errors.py."""
import hashlib
import json

from fastapi import APIRouter, Depends, Query, Request, Response

from app.api.deps import Companies, Relatives, Tickers, Valuations
from app.api.limits import compute_limit
from app.api.models import CompanyView, TickerHit
from app.api.params import Ticker
from app.engine import residual_income as ri_eng
from app.engine.patch import PatchRequest, PatchResult
from app.engine.quality import QualityReport
from app.engine.roic import RoicTree
from app.engine.schemas import Assumptions, MCConfig, MCRequest, MCResult, SensitivityGrid, SensitivityRequest, ValuationRequest, ValuationResult
from app.engine.stress import StressReport, StressRequest
from app.services.quality import QualityService
from app.services.roic import RoicService

router = APIRouter(prefix="/api")


class ValuationRequest(ValuationRequest):  # accepts either model's assumptions; "model" is implied by the company (ponytail: no explicit discriminator)
    assumptions: Assumptions | ri_eng.RIAssumptions


class SensitivityRequest(SensitivityRequest):
    assumptions: Assumptions | ri_eng.RIAssumptions


class MCRequest(MCRequest):
    assumptions: Assumptions | ri_eng.RIAssumptions


@router.get("/tickers/search", response_model=list[TickerHit])
def search(response: Response, svc: Tickers, q: str = Query(min_length=1, max_length=40), limit: int = Query(10, ge=1, le=50)):
    # SEC's ticker list changes at most daily: let the browser reuse a result while the user types and retypes (#74)
    response.headers["Cache-Control"] = "private, max-age=300"
    return svc.search(q, limit)


def etag(payload: object) -> str:
    """Weak ETag over the whole payload: it changes with the data version (#45) and with any change in defaults."""
    return 'W/"' + hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:20] + '"'


@router.get("/companies/{ticker}", response_model=CompanyView, response_model_exclude_unset=True,
            responses={304: {"description": "unchanged since the ETag in If-None-Match"}})
def company(ticker: Ticker, svc: Companies, request: Request, response: Response):
    payload = svc.get(ticker).payload
    tag = etag(payload)
    if tag in {t.strip() for t in request.headers.get("if-none-match", "").split(",")}:
        return Response(status_code=304, headers={"ETag": tag, "Cache-Control": "no-cache"})
    response.headers["ETag"] = tag
    response.headers["Cache-Control"] = "no-cache"  # always revalidate; a 304 skips the ~100 kB body
    return payload


@router.post("/companies/{ticker}/refresh", response_model=CompanyView, response_model_exclude_unset=True,
             responses={429: {"description": "refreshed less than 10 s ago"}, 503: {}})
def refresh(ticker: Ticker, svc: Companies, rel: Relatives):
    """Re-check SEC (one small request if nothing new was filed) and prices, rebuild, and return the new company payload."""
    ctx = svc.refresh(ticker)
    rel.invalidate(ticker.upper())
    return ctx.payload


@router.post("/companies/{ticker}/valuation", response_model=ValuationResult | ri_eng.RIResult, dependencies=[Depends(compute_limit)])
def valuation(ticker: Ticker, req: ValuationRequest, svc: Valuations, reverse: bool = True, gradient: bool = False):
    return svc.value(ticker, req.assumptions, reverse=reverse, gradient=gradient)


@router.post("/companies/{ticker}/sensitivity", response_model=SensitivityGrid, dependencies=[Depends(compute_limit)])
def sens(ticker: Ticker, req: SensitivityRequest, svc: Valuations):
    return svc.sensitivity(ticker, req.assumptions, req.x, req.y)


@router.post("/companies/{ticker}/montecarlo/defaults", response_model=MCConfig, dependencies=[Depends(compute_limit)])
def mc_defaults(ticker: Ticker, req: ValuationRequest, svc: Valuations):
    """Default distributions + correlations centred on the given assumptions (to populate the editor)."""
    return svc.mc_defaults(ticker, req.assumptions)


@router.post("/companies/{ticker}/montecarlo", response_model=MCResult, dependencies=[Depends(compute_limit)])
def mc(ticker: Ticker, req: MCRequest, svc: Valuations):
    return svc.monte_carlo(ticker, req.assumptions, req.config, req.n, req.seed, req.mixture)


@router.post("/companies/{ticker}/patch", response_model=PatchResult, dependencies=[Depends(compute_limit)])
def patch_assumptions(ticker: Ticker, req: PatchRequest, svc: Valuations, reverse: bool = False):
    """Apply an AssumptionPatch (set / add / mul / path ops, clamped to the limits) and value it next to the input."""
    return svc.patch(ticker, req.assumptions, req.patch, reverse=reverse)


@router.post("/companies/{ticker}/stress", response_model=StressReport, dependencies=[Depends(compute_limit)])
def stress(ticker: Ticker, req: StressRequest, svc: Valuations):
    """Value the company under macro stress templates (2008 crisis, 2022 rates, 2020 pandemic) as AssumptionPatches (#108)."""
    return svc.stress(ticker, req.assumptions, req.templates)


@router.get("/companies/{ticker}/quality", response_model=QualityReport)
def quality(ticker: Ticker, svc: Companies):
    """Altman Z / Z'', Beneish M and Piotroski F for the latest fiscal year, every component with its formula (#105)."""
    return QualityService(svc).report(ticker)


@router.get("/companies/{ticker}/roic", response_model=RoicTree)
def roic(ticker: Ticker, svc: Companies):
    """ROIC = NOPAT margin x capital turnover per fiscal year, reinvestment rate, return on new capital and the
    implied sustainable growth (3-year reinvestment rate x ROIC) (#118)."""
    return RoicService(svc).tree(ticker)
