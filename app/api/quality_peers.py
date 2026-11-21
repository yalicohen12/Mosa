"""Quality-score peer percentiles controller (#105, ADR 019): HTTP shapes and wiring only."""
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.deps import Companies
from app.api.params import Ticker
from app.services.quality_peers import PeerRank, QualityPeerService, QualityPeersService
from app.universe.repository import UniverseRepository

router = APIRouter(prefix="/api", tags=["quality"])

_peers = QualityPeerService(UniverseRepository())  # one instance: it holds the universe cross-section in memory


class PeerRankOut(BaseModel):
    score: float
    percentile: float
    n: int
    median: float
    group: str
    widened: bool

    @classmethod
    def of(cls, r: PeerRank | None) -> "PeerRankOut | None":
        return None if r is None else cls(score=r.score, percentile=r.percentile, n=r.n, median=r.median, group=r.group.label,
                                          widened=r.group.widened)


class QualityPeersOut(BaseModel):
    available: bool
    reason: str | None
    as_of: str | None
    altman_z2: PeerRankOut | None
    piotroski: PeerRankOut | None
    note: str


def quality_peers_service(companies: Companies) -> QualityPeersService:
    return QualityPeersService(companies, _peers)


Service = Annotated[QualityPeersService, Depends(quality_peers_service)]


@router.get("/companies/{ticker}/quality/peers", response_model=QualityPeersOut)
def quality_peers(ticker: Ticker, svc: Service) -> QualityPeersOut:
    """Where the company's Altman Z'' and Piotroski F sit among US operating filers in its industry (2-digit SIC, then
    SIC division, then all), from the SEC frames universe. `available` is false until the universe is built."""
    q = svc.for_company(ticker)
    return QualityPeersOut(available=q.available, reason=q.reason, as_of=q.as_of, altman_z2=PeerRankOut.of(q.altman_z2),
                           piotroski=PeerRankOut.of(q.piotroski), note=q.note)
