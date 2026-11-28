"""Provenance controller (#107, ADR 030): HTTP shape only; the tree is built by ProvenanceService."""
from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import ContainerDep
from app.api.params import Ticker
from app.services.provenance import Provenance, ProvenanceService

router = APIRouter(prefix="/api", tags=["provenance"])


def provenance_service(c: ContainerDep) -> ProvenanceService:
    return c.provenance


@router.get("/companies/{ticker}/provenance", response_model=Provenance)
def provenance(ticker: Ticker, svc: Annotated[ProvenanceService, Depends(provenance_service)]) -> Provenance:
    """Why this number: value per share down to the us-gaap tags and EDGAR filings it is built from. Errors like the other company endpoints."""
    return svc.get(ticker)
