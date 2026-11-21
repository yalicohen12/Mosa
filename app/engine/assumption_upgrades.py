"""Upgrade stored assumptions JSON to the current schema on read (#45, ADR 018).

Saved scenarios and snapshots keep the `assumptions_version` they were written with. When the Assumptions model
changes in a way old JSON can't satisfy (a renamed or newly required field, a changed unit), bump ASSUMPTIONS_VERSION
and register one step here that turns version n JSON into version n+1 JSON. Readers call `upgrade` before validating,
so rows written by any earlier version keep loading. Steps work on plain dicts and never import the rest of Mosa.
"""
from collections.abc import Callable

from app.engine.schemas import ASSUMPTIONS_VERSION

Step = Callable[[dict[str, object]], dict[str, object]]

# from_version -> step to from_version + 1. Empty while the schema is at version 1; the first change adds UPGRADES[1].
UPGRADES: dict[int, Step] = {}


class UnknownAssumptionsVersion(ValueError):
    """Stored assumptions are newer than this code, or a step is missing from UPGRADES."""


def upgrade(raw: dict[str, object], version: int, target: int = ASSUMPTIONS_VERSION,
            steps: dict[int, Step] | None = None) -> dict[str, object]:
    """`raw` (stored at `version`) brought to `target` by applying each registered step in order."""
    steps = UPGRADES if steps is None else steps
    if version > target:
        raise UnknownAssumptionsVersion(f"assumptions version {version} is newer than this Mosa ({target}); upgrade Mosa")
    out = dict(raw)
    for v in range(version, target):
        if v not in steps:
            raise UnknownAssumptionsVersion(f"no upgrade step from assumptions version {v} to {v + 1}")
        out = steps[v](out)
    return out
