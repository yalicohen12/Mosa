"""Universe data types shared by sources, repository and service (ADR 016)."""
from dataclasses import dataclass


@dataclass(frozen=True)
class FrameJob:
    """One cross-sectional request: one tag, one unit, one period, for every filer in a market."""
    taxonomy: str  # us-gaap, ifrs-full, dei
    tag: str
    unit: str  # USD, shares
    period: str  # SEC frame id: CY2019 (annual duration) or CY2019Q4I (instant)

    @property
    def key(self) -> str:
        return f"{self.taxonomy}/{self.tag}/{self.unit}/{self.period}"


@dataclass(frozen=True)
class Fact:
    market: str  # US; later other markets
    entity_id: str  # market-local id: zero-padded CIK for US
    source: str  # sec-frames
    taxonomy: str
    tag: str
    period: str
    value: float
    unit: str
    currency: str | None  # reporting currency for monetary units, None for shares
    period_end: str | None
    accession: str | None


@dataclass(frozen=True)
class Entity:
    market: str
    entity_id: str
    name: str | None
    location: str | None  # e.g. US-CA
