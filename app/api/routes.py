"""Company and valuation controller (ADR 019): request/response shapes and wiring only.

Rules live in CompanyContextService and ValuationService; domain and data errors become HTTP in app/api/errors.py."""
from fastapi import APIRouter, Query

from app.api.deps import Companies, Tickers, Valuations
from app.api.models import CompanyView, TickerHit
from app.engine import residual_income as ri_eng
from app.engine.schemas import (Assumptions, MCConfig, MCRequest, MCResult, SensitivityGrid, SensitivityRequest, ValuationRequest,
                                ValuationResult)

router = APIRouter(prefix="/api")


class ValuationRequest(ValuationRequest):  # accepts either model's assumptions; "model" is implied by the company (ponytail: no explicit discriminator)
    assumptions: Assumptions | ri_eng.RIAssumptions


class SensitivityRequest(SensitivityRequest):
    assumptions: Assumptions | ri_eng.RIAssumptions


class MCRequest(MCRequest):
    assumptions: Assumptions | ri_eng.RIAssumptions


@router.get("/tickers/search", response_model=list[TickerHit])
def search(svc: Tickers, q: str = Query(min_length=1, max_length=40), limit: int = Query(10, ge=1, le=50)):
    return svc.search(q, limit)


@router.get("/companies/{ticker}", response_model=CompanyView, response_model_exclude_unset=True)
def company(ticker: str, svc: Companies):
    return svc.get(ticker).payload


@router.post("/companies/{ticker}/valuation", response_model=ValuationResult | ri_eng.RIResult)
def valuation(ticker: str, req: ValuationRequest, svc: Valuations, reverse: bool = True):
    return svc.value(ticker, req.assumptions, reverse=reverse)


@router.post("/companies/{ticker}/sensitivity", response_model=SensitivityGrid)
def sens(ticker: str, req: SensitivityRequest, svc: Valuations):
    return svc.sensitivity(ticker, req.assumptions, req.x, req.y)


@router.post("/companies/{ticker}/montecarlo/defaults", response_model=MCConfig)
def mc_defaults(ticker: str, req: ValuationRequest, svc: Valuations):
    """Default distributions + correlations centred on the given assumptions (to populate the editor)."""
    return svc.mc_defaults(ticker, req.assumptions)


@router.post("/companies/{ticker}/montecarlo", response_model=MCResult)
def mc(ticker: str, req: MCRequest, svc: Valuations):
    return svc.monte_carlo(ticker, req.assumptions, req.config, req.n, req.seed)
