"""Settings controller (ADR 019): HTTP shapes and wiring only; validation lives in SettingsService."""
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.repositories.settings import SettingsRepository
from app.services.settings import DEFAULT_THRESHOLDS, SettingsService, VerdictThresholds

router = APIRouter(prefix="/api/settings", tags=["settings"])


class VerdictThresholdsOut(BaseModel):
    mos_undervalued: float
    mos_overvalued: float
    is_default: bool
    default_mos_undervalued: float
    default_mos_overvalued: float


def settings_service() -> SettingsService:
    return SettingsService(SettingsRepository())


Service = Annotated[SettingsService, Depends(settings_service)]


def _out(t: VerdictThresholds, is_default: bool) -> VerdictThresholdsOut:
    return VerdictThresholdsOut(mos_undervalued=t.mos_undervalued, mos_overvalued=t.mos_overvalued, is_default=is_default,
                                default_mos_undervalued=DEFAULT_THRESHOLDS.mos_undervalued,
                                default_mos_overvalued=DEFAULT_THRESHOLDS.mos_overvalued)


@router.get("/verdict", response_model=VerdictThresholdsOut)
def get_verdict_thresholds(svc: Service) -> VerdictThresholdsOut:
    """Margin-of-safety thresholds for the Undervalued / Fair / Overvalued bands."""
    t, d = svc.thresholds()
    return _out(t, d)


@router.put("/verdict", response_model=VerdictThresholdsOut)
def put_verdict_thresholds(body: VerdictThresholds, svc: Service) -> VerdictThresholdsOut:
    """Store your own thresholds. Undervalued must be above Overvalued; each within ±90%."""
    return _out(svc.set_thresholds(body), body == DEFAULT_THRESHOLDS)


@router.delete("/verdict", response_model=VerdictThresholdsOut)
def reset_verdict_thresholds(svc: Service) -> VerdictThresholdsOut:
    """Back to the defaults (±20%)."""
    return _out(svc.reset_thresholds(), True)
