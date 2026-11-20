"""Reverse DCF: which single assumption makes value == market price (others held)."""
from dataclasses import replace

import numpy as np

from app.engine.dcf import ParamArrays, dcf_core, params_from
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


def _with(p: ParamArrays, var: str, x) -> ParamArrays:
    if var == "revenue_growth_y1":
        return replace(p, growth_y1=x)
    if var == "ebit_margin_target":
        return replace(p, margin_target=x)
    if var == "wacc":
        return replace(p, wacc=x)
    return replace(p, g=x)


def _current(a: Assumptions, var: str) -> float:
    return a.wacc if var == "wacc" else getattr(a, var)


def solve_reverse(base: BaseInputs, a: Assumptions, var: str) -> ReverseSolve:
    cur = _current(a, var)
    if base.price is None:
        return ReverseSolve(solved=False, current=cur, reason="no market price")
    if var == "terminal_growth" and a.terminal_method != "gordon":
        return ReverseSolve(solved=False, current=cur, reason="n/a for exit multiple")
    if a.growth_path is not None and var == "revenue_growth_y1":
        return ReverseSolve(solved=False, current=cur, reason="n/a with a custom growth path")
    lo, hi = _bounds(a, var)
    if lo >= hi:
        return ReverseSolve(solved=False, current=cur, reason="no feasible range")
    p = params_from(a)
    xs = np.linspace(lo, hi, 201)
    f = dcf_core(base, _with(p, var, xs))["value_per_share"] - base.price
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
    x0, x1 = xs[i], xs[i + 1]
    f0 = f[i]
    for _ in range(50):
        mid = (x0 + x1) / 2
        fm = dcf_core(base, _with(p, var, mid))["value_per_share"][0] - base.price
        if f0 * fm <= 0:
            x1 = mid
        else:
            x0, f0 = mid, fm
    return ReverseSolve(solved=True, implied=float((x0 + x1) / 2), current=cur)


def solve_all(base: BaseInputs, a: Assumptions) -> dict[str, ReverseSolve]:
    return {v: solve_reverse(base, a, v) for v in VARS}
