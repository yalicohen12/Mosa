"""2-D sensitivity grid in a single array call."""
import numpy as np

from app.engine.dcf import apply_overrides, dcf_core, params_from
from app.engine.inputs import BaseInputs
from app.engine.schemas import MIN_SPREAD, Assumptions, AxisSpec, SensitivityAxis, SensitivityGrid


def _center(a: Assumptions, axis: AxisSpec) -> float:
    if axis.center is not None:
        return axis.center
    return a.wacc if axis.param == "wacc" else getattr(a, "exit_ebitda_multiple" if axis.param == "exit_ebitda_multiple" else axis.param)


def na_reasons(vals: np.ndarray, g_arr: np.ndarray | None, rf: float, spread_bad: np.ndarray | None) -> list[list[str | None]]:
    """Per-cell reason for a missing value, so the UI can say why a cell is empty instead of leaving a blank."""
    out = np.full(vals.shape, None, dtype=object)
    nan = np.isnan(vals)
    out[nan] = "invalid"
    if spread_bad is not None:
        out[nan & spread_bad] = "spread_too_small"
    if g_arr is not None:
        out[nan & (g_arr > rf)] = "growth_above_risk_free"  # checked last: the binding constraint the user can fix
    return out.tolist()


def default_axes(a: Assumptions) -> tuple[AxisSpec, AxisSpec]:
    x = AxisSpec(param="wacc", step=0.005, n=9)
    y = AxisSpec(param="terminal_growth", step=0.0025, n=7) if a.terminal_method == "gordon" \
        else AxisSpec(param="exit_ebitda_multiple", step=1.0, n=7)
    return x, y


def sensitivity(base: BaseInputs, a: Assumptions, x: AxisSpec | None = None, y: AxisSpec | None = None) -> SensitivityGrid:
    dx, dy = default_axes(a)
    x, y = x or dx, y or dy
    xs = _center(a, x) + (np.arange(x.n) - x.n // 2) * x.step
    ys = _center(a, y) + (np.arange(y.n) - y.n // 2) * y.step
    gx, gy = np.meshgrid(xs, ys)  # shape (ny, nx)
    p = apply_overrides(a, params_from(a), {x.param: gx.ravel(), y.param: gy.ravel()})  # same coupling rules as value()
    vals = dcf_core(base, p)["value_per_share"].reshape(gx.shape)
    # invalid cells: Gordon needs spread and g <= rf (NaN already comes from dcf_core for the spread)
    g_arr = spread_bad = None
    if a.terminal_method == "gordon":
        g_arr = np.broadcast_to(np.asarray(p.g, float), gx.ravel().shape).reshape(gx.shape)
        wt = np.broadcast_to(np.asarray(p.wacc, float) + np.asarray(p.wacc_t_delta, float), gx.ravel().shape).reshape(gx.shape)
        spread_bad = wt - g_arr < MIN_SPREAD
        vals = np.where(g_arr > a.risk_free, np.nan, vals)
    ok = ~np.isnan(vals)
    pr = base.price
    values = [[float(v) if o else None for v, o in zip(r, ro)] for r, ro in zip(vals, ok)]
    upside = [[(v / pr - 1) if (v is not None and pr) else None for v in r] for r in values]
    return SensitivityGrid(x=SensitivityAxis(param=x.param, values=[float(v) for v in xs]), y=SensitivityAxis(param=y.param, values=[float(v) for v in ys]),
                           values=values, upside=upside, price=pr, base_cell=(y.n // 2, x.n // 2),
                           na_reason=na_reasons(vals, g_arr, a.risk_free, spread_bad))
