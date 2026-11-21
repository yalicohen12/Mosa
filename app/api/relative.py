"""Relative valuation controller (ADR 019): request/response shapes and wiring only; RelativeService does the work."""
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.api.deps import Relatives
from app.api.limits import compute_limit
from app.api.models import PeersPutResult, PeersView, RelativeView
from app.api.params import Ticker, TickerItem
from app.engine import residual_income as ri_eng
from app.engine.schemas import Assumptions

router = APIRouter(prefix="/api")


class PeersBody(BaseModel):
    tickers: list[TickerItem] | None = Field(default=None, max_length=15)  # None/[] -> reset to default; same cap as the store


class RelativeRequest(BaseModel):
    """The user's live assumptions (either model's) and the DCF/RI weight of the blend."""
    assumptions: Assumptions | ri_eng.RIAssumptions
    dcf_weight: float = Field(0.5, ge=0, le=1)


@router.get("/companies/{ticker}/relative", response_model=RelativeView, response_model_exclude_unset=True)
def relative_view(ticker: Ticker, svc: Relatives, dcf_weight: float = Query(0.5, ge=0, le=1)):
    """Defaults only: the DCF side is the default bear/base/bull scenario values. POST uses the user's live assumptions."""
    return svc.view(ticker, dcf_weight)


@router.post("/companies/{ticker}/relative", response_model=RelativeView, response_model_exclude_unset=True,
              dependencies=[Depends(compute_limit)])
def relative_live(ticker: Ticker, req: RelativeRequest, svc: Relatives):
    """Same view, with the DCF (or RI) side valued from the user's live assumptions. Peers and history stay cached;
    only one valuation runs per request."""
    return svc.live(ticker, req.assumptions, req.dcf_weight)


@router.get("/companies/{ticker}/peers", response_model=PeersView)
def get_peers(ticker: Ticker, svc: Relatives):
    return svc.peers_view(ticker)


@router.put("/companies/{ticker}/peers", response_model=PeersPutResult)
def put_peers(ticker: Ticker, body: PeersBody, svc: Relatives):
    return svc.set_peers(ticker, body.tickers)
