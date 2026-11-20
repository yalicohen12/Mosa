"""A universe source adapter: one per market (ADR 016)."""
from typing import Protocol

from app.universe.models import Entity, Fact, FrameJob


class UniverseSource(Protocol):
    market: str
    source: str

    def jobs(self, years: list[int]) -> list[FrameJob]: ...

    def fetch(self, job: FrameJob) -> tuple[list[Fact], list[Entity]]:
        """All facts and entities for one job; ([], []) when the frame does not exist."""
        ...
