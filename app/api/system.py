"""Operational status: cache sizes and hit rates and upstream rate limiters."""
from fastapi import APIRouter

from app import config
from app.api.deps import ContainerDep
from app.api.models import MarketRates, SystemStatus
from app.core import cache, ratelimit

router = APIRouter(prefix="/api/system")


@router.get("/status", response_model=SystemStatus)
def status(_: ContainerDep) -> dict[str, object]:
    """Depends on the container so its services (and their caches) exist before the registry is read."""
    return {"normalizer_version": config.NORMALIZER_VERSION, "caches": cache.all_stats(), "upstream": ratelimit.all_stats()}


@router.get("/rates", response_model=MarketRates)
def rates(c: ContainerDep) -> dict[str, object]:
    """Treasury curve, 10y breakeven inflation and the Baa credit spread, with series and dates (#109)."""
    return c.rates.current()
