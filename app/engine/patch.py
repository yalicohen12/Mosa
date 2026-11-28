"""AssumptionPatch (#98): one typed, validated way to edit DCF Assumptions.

Stress templates, saved scenarios, shared links and agents (MCP) all describe a change as a patch instead of each
inventing its own mutation path. `apply_patch` is pure: it clamps every value to LIMITS (with a warning, never
silently), materialises the per-year growth path for path operations, keeps the horizon invariants, and re-validates
through the Assumptions model so cross-field rules (WACC above terminal growth, ...) still apply.
"""
from __future__ import annotations

from typing import Literal, get_args

from pydantic import BaseModel, Field, ValidationError, model_validator

from app.engine.schemas import LIMITS, Assumptions, ValuationResult

# Numeric fields a patch may change. growth_path is reachable only through path_add / path_set.
PatchField = Literal[
    "horizon_years", "revenue_growth_y1", "revenue_growth_end", "ebit_margin_start", "ebit_margin_target",
    "margin_converge_years", "tax_rate", "da_pct_rev_start", "da_pct_rev_end", "capex_pct_rev_start", "capex_pct_rev_end",
    "nwc_pct_delta_rev", "sbc_pct_rev", "wacc_override", "risk_free", "beta", "equity_risk_premium", "specific_premium",
    "cost_of_debt_pretax", "debt_weight", "terminal_growth", "exit_ebitda_multiple", "growth_hold_years",
    "terminal_wacc_delta", "growth_path",
]
PATCH_FIELDS: frozenset[str] = frozenset(get_args(PatchField))
PatchOpName = Literal["set", "add", "mul", "path_add", "path_set"]
PatchSource = Literal["user", "stress", "scenario", "agent", "import"]

INT_FIELDS = {"horizon_years", "margin_converge_years", "growth_hold_years"}
# bounds for fields whose limits live on the model rather than in LIMITS
EXTRA_LIMITS: dict[str, tuple[float, float]] = {
    "horizon_years": (5, 10), "margin_converge_years": (1, 10), "growth_hold_years": (0, 5), "terminal_wacc_delta": (-0.05, 0.05),
}


class PatchError(ValueError):
    """The patch cannot be applied (wrong op for the field, or the result breaks a cross-field rule)."""


class PatchOp(BaseModel):
    field: PatchField
    op: PatchOpName
    value: float
    years: list[int] | None = Field(default=None, max_length=10)  # 1-based forecast years for path ops; None = every year

    @model_validator(mode="after")
    def _check(self):
        path_op = self.op in ("path_add", "path_set")
        if path_op != (self.field == "growth_path"):
            raise ValueError("path_add / path_set apply to growth_path only, and growth_path accepts only those ops")
        if self.years is not None:
            if not path_op:
                raise ValueError("years is only valid for path ops")
            if any(y < 1 or y > 10 for y in self.years):
                raise ValueError("years are 1-based forecast years between 1 and 10")
        return self


class AssumptionPatch(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    ops: list[PatchOp] = Field(min_length=1, max_length=30)
    source: PatchSource = "user"
    rationale: str | None = Field(default=None, max_length=500)


class FieldChange(BaseModel):
    field: str
    before: float | list[float] | None
    after: float | list[float] | None


def growth_schedule(a: Assumptions) -> list[float]:
    """The per-year revenue growth the DCF uses (mirrors dcf._dcf_core): the custom path, or y1 held, then a linear fade."""
    if a.growth_path is not None:
        return list(a.growth_path)
    n, h = a.horizon_years, a.growth_hold_years
    g1 = a.revenue_growth_y1
    ge = a.terminal_growth if a.revenue_growth_end is None else a.revenue_growth_end
    return [g1 + (ge - g1) * max(t - 1 - h, 0) / max(n - 1 - h, 1) for t in range(1, n + 1)]


def _bounds(field: str) -> tuple[float, float]:
    return EXTRA_LIMITS.get(field) or LIMITS[field]


def _clamp(field: str, v: float, warnings: list[str]) -> float:
    lo, hi = _bounds(field)
    c = min(max(v, lo), hi)
    if field in INT_FIELDS:
        c = round(c)
    if abs(c - v) > 1e-12:
        warnings.append(f"{field}: {v:g} clamped to {c:g} (allowed {lo:g} to {hi:g})")
    return c


def _current(a: Assumptions, field: str) -> float:
    """Starting value for add/mul. Optional fields fall back to what the engine actually uses."""
    if field == "wacc_override":
        return a.wacc
    if field == "revenue_growth_end" and a.revenue_growth_end is None:
        return a.terminal_growth
    return float(getattr(a, field))


def apply_patch(a: Assumptions, p: AssumptionPatch) -> tuple[Assumptions, list[str]]:
    """Apply the ops in order. Returns (validated Assumptions, warnings). Raises PatchError if the result is invalid."""
    d = a.model_dump()
    warnings: list[str] = []
    for op in p.ops:
        cur = Assumptions.model_construct(**d)  # current state without re-validating mid-patch
        if op.field == "growth_path":
            path = growth_schedule(cur)
            years = op.years or list(range(1, len(path) + 1))
            for y in years:
                if y > len(path):
                    warnings.append(f"growth_path: year {y} is beyond the {len(path)}-year horizon; ignored")
                    continue
                v = path[y - 1] + op.value if op.op == "path_add" else op.value
                path[y - 1] = _clamp("growth_path", v, warnings)
            d["growth_path"] = path
            continue
        base = _current(cur, op.field)
        v = op.value if op.op == "set" else base + op.value if op.op == "add" else base * op.value
        d[op.field] = _clamp(op.field, v, warnings)
        if op.field == "horizon_years":
            n = int(d["horizon_years"])
            if d.get("growth_path") is not None and len(d["growth_path"]) != n:  # keep the path's shape: cut, or extend with its last year
                gp = list(d["growth_path"])
                d["growth_path"] = gp[:n] + [gp[-1]] * (n - len(gp))
                warnings.append(f"growth_path resized to {n} years to match horizon_years")
            if d["margin_converge_years"] > n:
                d["margin_converge_years"] = n
                warnings.append(f"margin_converge_years reduced to {n} to fit the horizon")
    try:
        return Assumptions.model_validate(d), warnings
    except ValidationError as e:
        msgs = "; ".join(err["msg"].removeprefix("Value error, ") for err in e.errors())
        raise PatchError(f"patch '{p.label}' gives invalid assumptions: {msgs}") from e


def changes(before: Assumptions, after: Assumptions) -> list[FieldChange]:
    """Fields whose value the patch changed (growth_path compared as lists)."""
    out = []
    b, a = before.model_dump(), after.model_dump()
    for k in a:
        if b[k] != a[k] and k in PATCH_FIELDS:
            out.append(FieldChange(field=k, before=b[k], after=a[k]))
    return out


class PatchRequest(BaseModel):
    assumptions: Assumptions
    patch: AssumptionPatch


class PatchResult(BaseModel):
    label: str
    source: PatchSource
    assumptions: Assumptions          # the patched, validated assumptions
    warnings: list[str]               # clamps and resizes the patch caused
    changes: list[FieldChange]
    value_before: float | None        # value per share with the input assumptions
    value_after: float | None
    delta: float | None               # value_after - value_before
    delta_pct: float | None
    result: ValuationResult           # full valuation with the patched assumptions
