"""Residual income (financials). Array-friendly like dcf.py: ri_core takes scalars or (n,) arrays, NaN marks invalid cells.
Math: docs/models/residual-income.md."""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from pydantic import BaseModel, Field, model_validator

from app.engine.schemas import AxisSpec, ReverseSolve, SensitivityAxis, SensitivityGrid
from app.engine.sensitivity import na_reasons

RI_MIN_SPREAD = 0.01  # Ke - g floor (1 pt)
RI_LIMITS = {
    "horizon_years": (5, 10), "roe_start": (-0.50, 0.60), "roe_end": (-0.20, 0.50), "payout": (0.0, 0.95),
    "cost_of_equity": (0.03, 0.25), "terminal_growth": (-0.02, 0.06), "persistence": (0.0, 1.0), "risk_free": (0.0, 0.10),
}


def _f(name):
    lo, hi = RI_LIMITS[name]
    return Field(ge=lo, le=hi)


class RIAssumptions(BaseModel):
    horizon_years: int = Field(default=10, ge=5, le=10)
    roe_start: float = _f("roe_start")
    roe_end: float = _f("roe_end")
    payout: float = _f("payout")
    cost_of_equity: float = _f("cost_of_equity")
    terminal_growth: float = _f("terminal_growth")
    use_tangible: bool
    persistence: float = Field(default=1.0, ge=0.0, le=1.0)
    risk_free: float = _f("risk_free")

    @model_validator(mode="after")
    def _cross(self):
        if self.cost_of_equity - self.terminal_growth < RI_MIN_SPREAD - 1e-12:
            raise ValueError("cost of equity must exceed terminal growth by at least 1 pt")
        if self.terminal_growth > self.risk_free:
            raise ValueError("terminal_growth must not exceed the risk-free rate")
        return self


@dataclass
class RIBase:
    book_value_ps: float  # opening BV/share on the basis chosen by derive (tangible or total)
    tangible_bv_ps: float
    total_bv_ps: float
    price: float | None
    diluted_shares: float  # millions
    ticker: str = ""
    warnings: tuple[str, ...] = ()


class RIRow(BaseModel):
    year: int
    roe: float
    bv_open: float
    ri: float
    pv: float


class RIResult(BaseModel):
    value_per_share: float
    bv0: float
    tv_pv: float  # PV of terminal residual income, per share
    tv_share: float | None  # tv_pv / value_per_share
    rows: list[RIRow]
    price: float | None = None
    upside: float | None = None
    margin_of_safety: float | None = None
    reverse: dict[str, ReverseSolve] | None = None  # keys: roe_end, cost_of_equity
    warnings: list[str] = []


@dataclass
class RIParams:
    roe_start: object
    roe_end: object
    payout: object
    ke: object
    g: object
    omega: object = 1.0
    N: int = 10


_FIELDS = ("roe_start", "roe_end", "payout", "ke", "g", "omega")


def params_from(a: RIAssumptions) -> RIParams:
    return RIParams(a.roe_start, a.roe_end, a.payout, a.cost_of_equity, a.terminal_growth, a.persistence, a.horizon_years)


def bv0_of(base: RIBase, a: RIAssumptions) -> float:
    return base.tangible_bv_ps if a.use_tangible else base.total_bv_ps


def _col(x):
    return np.atleast_1d(np.asarray(x, dtype=float))[:, None]


def ri_core(bv0: float, p: RIParams, *, detail: bool = False) -> dict[str, np.ndarray]:
    """value_per_share, tv_pv, tv_share, sum_pv: shape (n,); detail=True adds (n,N) roe, bv_open, ri, pv."""
    with np.errstate(divide="ignore", invalid="ignore"):
        N = p.N
        c = {k: _col(getattr(p, k)) for k in _FIELDS}
        t = np.arange(1, N + 1, dtype=float)[None, :]
        roe = c["roe_start"] + (c["roe_end"] - c["roe_start"]) * (t - 1) / max(N - 1, 1)
        bv_close = bv0 * np.cumprod(1 + roe * (1 - c["payout"]), axis=1)
        bv_open = np.concatenate([np.full((bv_close.shape[0], 1), float(bv0)), bv_close[:, :-1]], axis=1)
        ke = c["ke"]
        ri = (roe - ke) * bv_open
        pv = ri * (1 + ke) ** -t
        # terminal: RI_{N+1} = (ROE_end - Ke) BV_N; excess return decays by omega a year while book grows at g; omega=1 gives /(Ke - g)
        ri_next = (c["roe_end"] - ke) * bv_close[:, -1:]
        denom = 1 + ke - c["omega"] * (1 + c["g"])
        ok = (ke - c["g"]) >= RI_MIN_SPREAD - 1e-12
        tv_pv = np.where(ok, ri_next / np.where(ok, denom, 1.0), np.nan) * (1 + ke) ** -N
        sum_pv = pv.sum(axis=1, keepdims=True)
        val = bv0 + sum_pv + tv_pv
        out = {"value_per_share": val[:, 0], "tv_pv": tv_pv[:, 0], "sum_pv": sum_pv[:, 0],
               "tv_share": np.where(val > 0, tv_pv / val, np.nan)[:, 0]}
        if detail:
            out.update(roe=np.broadcast_to(roe, bv_open.shape), bv_open=bv_open, ri=ri, pv=pv)
        return out


def ri_value(base: RIBase, a: RIAssumptions, *, reverse: bool = True) -> RIResult:
    bv0 = bv0_of(base, a)
    r = ri_core(bv0, params_from(a), detail=True)
    vps = float(r["value_per_share"][0])
    rows = [RIRow(year=i + 1, roe=float(r["roe"][0, i]), bv_open=float(r["bv_open"][0, i]), ri=float(r["ri"][0, i]), pv=float(r["pv"][0, i]))
            for i in range(a.horizon_years)]
    tvs = float(r["tv_share"][0])
    warn = list(base.warnings)
    if tvs > 0.75:
        warn.append(f"Terminal value is {tvs:.0%} of value (>75%): the result leans on terminal assumptions")
    if vps <= 0:
        warn.append("Equity value is not positive")
    if base.price is None:
        warn.append("No market price available")
    res = RIResult(value_per_share=vps, bv0=bv0, tv_pv=float(r["tv_pv"][0]), tv_share=None if np.isnan(tvs) else tvs, rows=rows, price=base.price,
                   upside=(vps / base.price - 1) if base.price else None,
                   margin_of_safety=(1 - base.price / vps) if base.price and vps > 0 else None, warnings=warn)
    if reverse and base.price:
        res.reverse = reverse_ri(base, a)
    return res


# ---- reverse ----
def _bounds(a: RIAssumptions, var: str) -> tuple[float, float]:
    if var == "roe_end":
        return -0.10, 0.50
    return max(a.terminal_growth + RI_MIN_SPREAD, 0.03), 0.25


def _with(p: RIParams, var: str, x) -> RIParams:
    return replace(p, roe_end=x) if var == "roe_end" else replace(p, ke=x)


def _solve(base: RIBase, a: RIAssumptions, var: str) -> ReverseSolve:
    cur = a.roe_end if var == "roe_end" else a.cost_of_equity
    if base.price is None:
        return ReverseSolve(solved=False, current=cur, reason="no market price")
    lo, hi = _bounds(a, var)
    bv0, p = bv0_of(base, a), params_from(a)
    xs = np.linspace(lo, hi, 201)
    f = ri_core(bv0, _with(p, var, xs))["value_per_share"] - base.price
    ok = ~np.isnan(f)
    idx = [i for i in range(200) if ok[i] and ok[i + 1] and f[i] * f[i + 1] <= 0]
    if not idx:
        if not ok.any():
            return ReverseSolve(solved=False, current=cur, reason="no valid values in range")
        return ReverseSolve(solved=False, current=cur, reason="price above value at upper bound" if np.all(f[ok] < 0) else "price below value at lower bound")
    i = min(idx, key=lambda j: abs((xs[j] + xs[j + 1]) / 2 - cur))
    x0, x1, f0 = xs[i], xs[i + 1], f[i]
    for _ in range(50):
        mid = (x0 + x1) / 2
        fm = ri_core(bv0, _with(p, var, mid))["value_per_share"][0] - base.price
        if f0 * fm <= 0:
            x1 = mid
        else:
            x0, f0 = mid, fm
    return ReverseSolve(solved=True, implied=float((x0 + x1) / 2), current=cur)


def reverse_ri(base: RIBase, a: RIAssumptions) -> dict[str, ReverseSolve]:
    """Value == price: roe_end (others held) and cost_of_equity (others held)."""
    return {v: _solve(base, a, v) for v in ("roe_end", "cost_of_equity")}


# ---- sensitivity ----
_ATTR = {"cost_of_equity": "ke", "roe_end": "roe_end", "roe_start": "roe_start", "terminal_growth": "g", "payout": "payout"}


def default_axes(a: RIAssumptions) -> tuple[AxisSpec, AxisSpec]:
    return AxisSpec(param="cost_of_equity", step=0.005, n=9), AxisSpec(param="roe_end", step=0.01, n=7)


def _center(a: RIAssumptions, axis: AxisSpec) -> float:
    return axis.center if axis.center is not None else getattr(a, axis.param)


def ri_sensitivity(base: RIBase, a: RIAssumptions, x: AxisSpec | None = None, y: AxisSpec | None = None) -> SensitivityGrid:
    dx, dy = default_axes(a)
    x, y = x or dx, y or dy
    for ax in (x, y):
        if ax.param not in _ATTR:
            raise ValueError(f"axis {ax.param!r} is not a residual-income parameter")
    xs = _center(a, x) + (np.arange(x.n) - x.n // 2) * x.step
    ys = _center(a, y) + (np.arange(y.n) - y.n // 2) * y.step
    gx, gy = np.meshgrid(xs, ys)
    p = replace(params_from(a), **{_ATTR[x.param]: gx.ravel(), _ATTR[y.param]: gy.ravel()})
    vals = ri_core(bv0_of(base, a), p)["value_per_share"].reshape(gx.shape)
    g_arr = np.broadcast_to(np.asarray(p.g, float), gx.size).reshape(gx.shape)
    ke_arr = np.broadcast_to(np.asarray(p.ke, float), gx.size).reshape(gx.shape)
    vals = np.where(g_arr > a.risk_free, np.nan, vals)
    pr = base.price
    values = [[None if np.isnan(v) else float(v) for v in r] for r in vals]
    upside = [[(v / pr - 1) if (v is not None and pr) else None for v in r] for r in values]
    return SensitivityGrid(x=SensitivityAxis(param=x.param, values=[float(v) for v in xs]), y=SensitivityAxis(param=y.param, values=[float(v) for v in ys]),
                           values=values, upside=upside, price=pr, base_cell=(y.n // 2, x.n // 2),
                           na_reason=na_reasons(vals, g_arr, a.risk_free, ke_arr - g_arr < RI_MIN_SPREAD - 1e-12))
