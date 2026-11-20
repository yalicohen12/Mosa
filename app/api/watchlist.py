"""Watchlist controller (ADR 019): HTTP shapes and wiring only; rules live in WatchlistService, SQL in WatchlistRepository.

Single default list (`/api/watchlist`) while Mosa is one user per install (ADR 012); the tables already support several."""
import math
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from app.api import routes
from app.api.errors import ApiError
from app.repositories.watchlists import WatchlistRepository
from app.services.watchlists import ListFull, NotWatched, Quote, QuoteError, WatchlistService, WatchRow

router = APIRouter(prefix="/api", tags=["watchlist"])
Ticker = Annotated[str, Path(pattern=r"^[A-Za-z][A-Za-z0-9.\-]{0,9}$")]


class WatchRowOut(BaseModel):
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
    error: str | None

    @classmethod
    def of(cls, r: WatchRow) -> "WatchRowOut":
        return cls(**r.__dict__)


class WatchlistOut(BaseModel):
    rows: list[WatchRowOut]
    theses: int
    kept_current: int


class CompanyContextQuoter:
    """Adapter from the company context cache to the service's Quoter protocol (moves into a service under #40)."""

    def quote(self, ticker: str) -> Quote:
        try:
            p = routes._get(ticker).payload
        except HTTPException as e:
            raise QuoteError(getattr(e, "code", "error"), str(e.detail), not_found=e.status_code == 404) from e
        v = (p.get("scenario_values") or {}).get("blended")
        return Quote(name=p.get("name"), price=p.get("price"), value=v if isinstance(v, (int, float)) and math.isfinite(v) else None,
                     latest_filing=p.get("latest_filing"))


def watchlist_service() -> WatchlistService:
    return WatchlistService(WatchlistRepository(), CompanyContextQuoter())


Service = Annotated[WatchlistService, Depends(watchlist_service)]


def _not_watched(t: str) -> ApiError:
    return ApiError(404, "not_watched", f"{t.upper()} is not on the watchlist")


@router.get("/watchlist", response_model=WatchlistOut)
def get_watchlist(svc: Service) -> WatchlistOut:
    w = svc.get()
    return WatchlistOut(rows=[WatchRowOut.of(r) for r in w.rows], theses=w.theses, kept_current=w.kept_current)


@router.put("/watchlist/{ticker}", response_model=WatchRowOut, responses={404: {}, 409: {"description": "list full"}})
def add_to_watchlist(ticker: Ticker, svc: Service) -> WatchRowOut:
    try:
        return WatchRowOut.of(svc.add(ticker))
    except QuoteError as e:
        raise ApiError(404 if e.not_found else 422, e.code, e.message) from e
    except ListFull as e:
        raise ApiError(409, "list_full", str(e)) from e


@router.delete("/watchlist/{ticker}", status_code=204, responses={404: {}})
def remove_from_watchlist(ticker: Ticker, svc: Service) -> Response:
    try:
        svc.remove(ticker)
    except NotWatched as e:
        raise _not_watched(ticker) from e
    return Response(status_code=204)


@router.post("/watchlist/{ticker}/seen", response_model=WatchRowOut, responses={404: {}})
def mark_watchlist_seen(ticker: Ticker, svc: Service) -> WatchRowOut:
    try:
        return WatchRowOut.of(svc.mark_seen(ticker))
    except NotWatched as e:
        raise _not_watched(ticker) from e
    except QuoteError as e:
        raise ApiError(422, e.code, e.message) from e
