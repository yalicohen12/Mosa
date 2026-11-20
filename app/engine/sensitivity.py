"""2-D sensitivity grid in a single array call."""
from dataclasses import replace

import numpy as np

from app.engine.dcf import dcf_core, params_from
from app.engine.inputs import BaseInputs
from app.engine.schemas import MIN_SPREAD, Assumptions, AxisSpec, SensitivityAxis, SensitivityGrid

_ATTR = {"wacc": "wacc", "terminal_growth": "g", "revenue_growth_y1": "growth_y1", "ebit_margin_target": "margin_target",
         "exit_ebitda_multiple": "exit_mult"}


def _center(a: Assumptions, axis: AxisSpec) -> float:
    if axis.center is not None:
        return axis.center
    return a.wacc if axis.param == "wacc" else getattr(a, "exit_ebitda_multiple" if axis.param == "exit_ebitda_multiple" else axis.param)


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
    p = params_from(a)
    kw = {_ATTR[x.param]: gx.ravel(), _ATTR[y.param]: gy.ravel()}
    if x.param == "revenue_growth_y1" or y.param == "revenue_growth_y1":
        kw.setdefault("growth_end", np.full(gx.size, p.growth_end))  # growth_end is fixed, not tied to y1
    p = replace(p, **kw)
    vals = dcf_core(base, p)["value_per_share"].reshape(gx.shape)
    # invalid cells: Gordon needs spread and g <= rf (NaN already comes from dcf_core for the spread)
    if a.terminal_method == "gordon":
        g_arr = np.broadcast_to(np.asarray(p.g, float), gx.ravel().shape).reshape(gx.shape)
        vals = np.where(g_arr > a.risk_free, np.nan, vals)
    ok = ~np.isnan(vals)
    pr = base.price
    values = [[float(v) if o else None for v, o in zip(r, ro)] for r, ro in zip(vals, ok)]
    upside = [[(v / pr - 1) if (v is not None and pr) else None for v in r] for r in values]
    return SensitivityGrid(x=SensitivityAxis(param=x.param, values=[float(v) for v in xs]), y=SensitivityAxis(param=y.param, values=[float(v) for v in ys]),
                           values=values, upside=upside, price=pr, base_cell=(y.n // 2, x.n // 2))
