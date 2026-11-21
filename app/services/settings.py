"""User settings service (ADR 019): validation and defaults for each settings key; SQL lives in SettingsRepository.

Verdict thresholds (#112): the bands are on margin of safety, MoS = 1 - price / value. The labels are always
Undervalued / Fair / Overvalued: descriptive bands on a model output, never an instruction to trade.
"""
from collections.abc import Callable
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from app.repositories.settings import SettingsRepository

USER = "local"  # one user per install (ADR 012)
VERDICT_KEY = "verdict_thresholds"


class VerdictThresholds(BaseModel):
    """MoS at or above `mos_undervalued` reads Undervalued; at or below `mos_overvalued`, Overvalued; Fair between."""
    model_config = ConfigDict(extra="forbid")
    mos_undervalued: float = Field(0.20, ge=0.0, le=0.9)
    mos_overvalued: float = Field(-0.20, ge=-0.9, le=0.0)

    @model_validator(mode="after")
    def _ordered(self) -> "VerdictThresholds":
        if self.mos_undervalued <= self.mos_overvalued:
            raise ValueError("mos_undervalued must be above mos_overvalued so the Fair band is not empty")
        return self


DEFAULT_THRESHOLDS = VerdictThresholds(mos_undervalued=0.20, mos_overvalued=-0.20)


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class SettingsService:
    def __init__(self, repo: SettingsRepository, clock: Callable[[], str] = _now) -> None:
        self._repo = repo
        self._clock = clock

    def thresholds(self) -> tuple[VerdictThresholds, bool]:
        """-> (thresholds, is_default). A stored value that no longer validates falls back to the defaults."""
        raw = self._repo.get(USER, VERDICT_KEY)
        if raw is None:
            return DEFAULT_THRESHOLDS, True
        try:
            return VerdictThresholds.model_validate(raw), False
        except ValidationError:
            return DEFAULT_THRESHOLDS, True

    def set_thresholds(self, t: VerdictThresholds) -> VerdictThresholds:
        self._repo.put(USER, VERDICT_KEY, t.model_dump(), self._clock())
        return t

    def reset_thresholds(self) -> VerdictThresholds:
        self._repo.delete(USER, VERDICT_KEY)
        return DEFAULT_THRESHOLDS
