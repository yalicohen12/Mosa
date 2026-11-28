"""Reverse DCF: which single assumption makes value == market price (others held)."""
import numpy as np

from app.engine.dcf import ParamArrays, apply_overrides, dcf_core, params_from
from app.engine.inputs import BaseInputs
from app.engine.schemas import MIN_SPREAD, Assumptions, ReverseSolve

VARS = ("revenue_growth_y1", "ebit_margin_target", "wacc", "terminal_growth")
LABELS = {"revenue_growth_y1": "year-1 growth", "ebit_margin_target": "target margin", "wacc": "WACC", "terminal_growth": "terminal growth"}


def _bounds(a: Assumptions, var: str) -> tuple[float, float]:
    if var == "revenue_growth_y1":
        return -0.20, 0.60
    if var == "ebit_margin_target":
        return -0.10, 0.60
    if var == "wacc":
        return max(a.terminal_growth + MIN_SPREAD, 0.03), 0.25
    return -0.02, min(a.risk_free, a.wacc - MIN_SPREAD)


def _with(a: Assumptions, p: ParamArrays, var: str, x) -> ParamArrays:
    return apply_overrides(a, p, {var: x})  # same coupling rules as value(), sensitivity and Monte Carlo


def _current(a: Assumptions, var: str) -> float:
    return a.wacc if var == "wacc" else getattr(a, var)


def solve_reverse(base: BaseInputs, a: Assumptions, var: str) -> ReverseSolve:
    cur = _current(a, var)
    if base.price is None:
        return ReverseSolve(solved=False, current=cur, reason="no market price")
    if var == "terminal_growth" and a.terminal_method != "gordon":
        return ReverseSolve(solved=False, current=cur, reason="n/a for exit multiple")
    lo, hi = _bounds(a, var)
    if lo >= hi:
        return ReverseSolve(solved=False, current=cur, reason="no feasible range")
    p = params_from(a)
    xs = np.linspace(lo, hi, 201)
    f = dcf_core(base, _with(a, p, var, xs))["value_per_share"] - base.price
    ok = ~np.isnan(f)
    idx = [i for i in range(200) if ok[i] and ok[i + 1] and f[i] * f[i + 1] <= 0]
    if not idx:
        valid = f[ok]
        if len(valid) == 0:
            return ReverseSolve(solved=False, current=cur, reason="no valid values in range")
        # value is not monotone the same way in every variable (it falls with WACC), so report the bound that gets closest
        j = int(np.argmin(np.where(ok, np.abs(f), np.inf)))
        side = "above" if np.all(valid < 0) else "below"
        return ReverseSolve(solved=False, current=cur, reason=f"price is {side} value even at {LABELS[var]} {xs[j]:.1%}")
    i = min(idx, key=lambda j: abs((xs[j] + xs[j + 1]) / 2 - cur))  # sign change closest to the current value
    x0, x1 = _zoom(base, a, p, var, xs[i], xs[i + 1], f[i])
    return ReverseSolve(solved=True, implied=float((x0 + x1) / 2), current=cur)


ZOOM_POINTS = 128  # each vectorised pass shrinks the bracket ~127x: 2 passes take a 0.4 pt grid cell to ~2.5e-7
ZOOM_TOL = 5e-7    # final bracket width; the reported midpoint is within 2.5e-7 of the root (UI shows 0.01 pt)


def _zoom(base: BaseInputs, a: Assumptions, p: ParamArrays, var: str, x0: float, x1: float, f0: float) -> tuple[float, float]:
    """Narrow a sign-change bracket with one batched dcf_core call per pass (replaces 50 scalar bisection calls, #38)."""
    while x1 - x0 > ZOOM_TOL:
        xs = np.linspace(x0, x1, ZOOM_POINTS)
        f = dcf_core(base, _with(a, p, var, xs))["value_per_share"] - base.price
        if f0 == 0:
            return x0, x0
        # first sub-interval whose ends straddle zero; NaN only at infeasible edges, which the outer grid already excluded
        cross = np.flatnonzero((np.sign(f[:-1]) * np.sign(f[1:]) <= 0) & ~np.isnan(f[:-1]) & ~np.isnan(f[1:]))
        if len(cross) == 0:  # numerical edge: keep the current bracket
            break
        j = int(cross[0])
        x0, x1, f0 = float(xs[j]), float(xs[j + 1]), float(f[j])
    return x0, x1


def solve_all(base: BaseInputs, a: Assumptions) -> dict[str, ReverseSolve]:
    return {v: solve_reverse(base, a, v) for v in VARS}
