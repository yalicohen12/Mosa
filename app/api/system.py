"""Operational status: cache sizes and hit rates (later also upstream rate limiters)."""
from fastapi import APIRouter

from app import config
from app.core import cache

router = APIRouter(prefix="/api/system")


@router.get("/status")
def status() -> dict[str, object]:
    return {"normalizer_version": config.NORMALIZER_VERSION, "caches": cache.all_stats()}
