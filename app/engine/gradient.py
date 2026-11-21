"""Per-field sensitivity of the DCF value per share (#70): dV/dx by central differences, plus curvature for the
fields where the value is visibly non-linear. Every perturbed assumption set is valued in ONE vectorised
dcf_core call (2 rows per field), so the whole gradient costs about as much as a single valuation.

The client uses it to show an instant estimate V0 + g*dx + 0.5*c*dx^2 while a slider moves, until the real value
arrives. Fields are the numeric assumptions behind the sliders; the same couplings as params_from() are applied
(WACC from risk-free/beta/ERP, terminal growth also ending the growth fade when revenue_growth_end is unset), and a
custom growth path is kept as it is, exactly as value() treats it.
"""
from __future__ import annotations

from dataclasses import replace

import numpy as np

from app.engine.dcf import ParamArrays, params_from, value_per_share_batch
from app.engine.inputs import BaseInputs
from app.engine.schemas import Assumptions

# field -> finite-difference step (rates in decimal; the multiple in turns)
STEPS: dict[str, float] = {
    "revenue_growth_y1": 1e-4, "revenue_growth_end": 1e-4, "ebit_margin_start": 1e-4, "ebit_margin_target": 1e-4,
    "tax_rate": 1e-4, "da_pct_rev_start": 1e-4, "da_pct_rev_end": 1e-4, "capex_pct_rev_start": 1e-4,
    "capex_pct_rev_end": 1e-4, "nwc_pct_delta_rev": 1e-4, "sbc_pct_rev": 1e-4, "wacc_override": 1e-4,
    "risk_free": 1e-4, "beta": 1e-3, "equity_risk_premium": 1e-4, "terminal_growth": 1e-4,
    "exit_ebitda_multiple": 1e-2, "terminal_roic": 1e-4,
}
# second derivative for the fields that move the discount rate, where a linear estimate drifts within a few slider steps
CURVED = ("terminal_growth", "risk_free", "wacc_override", "beta", "equity_risk_premium")


def _applicable(a: Assumptions) -> list[str]:
    out = []
    for k in STEPS:
        v = getattr(a, k)
        if v is None:  # optional field not in use (wacc_override unset, terminal_roic unset, fade to g)
            continue
        if k in ("risk_free", "beta", "equity_risk_premium") and a.wacc_override is not None:
            continue  # the override replaces the computed WACC: these do not move the value
        if k == "exit_ebitda_multiple" and a.terminal_method != "exit_multiple":
            continue
        out.append(k)
    return out


# assumption field -> ParamArrays field(s) it sets directly (same mapping as params_from)
_DIRECT: dict[str, tuple[str, ...]] = {
    "revenue_growth_y1": ("growth_y1",), "revenue_growth_end": ("growth_end",), "ebit_margin_start": ("margin_start",),
    "ebit_margin_target": ("margin_target",), "tax_rate": ("tax",), "da_pct_rev_start": ("da_start",), "da_pct_rev_end": ("da_end",),
    "capex_pct_rev_start": ("capex_start",), "capex_pct_rev_end": ("capex_end",), "nwc_pct_delta_rev": ("nwc",),
    "sbc_pct_rev": ("sbc",), "wacc_override": ("wacc",), "exit_ebitda_multiple": ("exit_mult",), "terminal_roic": ("roic_t",),
}
_NUMERIC = ("growth_y1", "growth_end", "margin_start", "margin_target", "tax", "da_start", "da_end", "capex_start", "capex_end",
            "nwc", "sbc", "wacc", "g", "exit_mult", "wacc_t_delta", "roic_t")


def _perturbed(a: Assumptions, keys: list[str]) -> ParamArrays:
    """Row 0 = a; rows 2i+1 / 2i+2 = a with keys[i] moved up / down one step. Built as arrays directly (no per-row model
    copies): this keeps the whole gradient under the cost of one valuation."""
    p = params_from(a)
    n = 1 + 2 * len(keys)
    cols = {f: np.full(n, float(getattr(p, f))) for f in _NUMERIC}
    for i, k in enumerate(keys):
        h, x = STEPS[k], float(getattr(a, k))
        rows = (1 + 2 * i, 2 + 2 * i)
        if k in _DIRECT:
            for f in _DIRECT[k]:
                cols[f][rows[0]], cols[f][rows[1]] = x + h, x - h
        elif k == "terminal_growth":  # also ends the growth fade when revenue_growth_end is unset (params_from)
            for f in ("g",) + (("growth_end",) if a.revenue_growth_end is None else ()):
                cols[f][rows[0]], cols[f][rows[1]] = x + h, x - h
        else:  # risk_free, beta, equity_risk_premium move the computed WACC
            cols["wacc"][rows[0]] = a.model_copy(update={k: x + h}).wacc
            cols["wacc"][rows[1]] = a.model_copy(update={k: x - h}).wacc
    gp = None if p.growth_path is None else np.repeat(np.atleast_2d(p.growth_path), n, axis=0)
    c = cols
    return replace(p, growth_path=gp, growth_y1=c["growth_y1"], growth_end=c["growth_end"], margin_start=c["margin_start"],
                   margin_target=c["margin_target"], tax=c["tax"], da_start=c["da_start"], da_end=c["da_end"],
                   capex_start=c["capex_start"], capex_end=c["capex_end"], nwc=c["nwc"], sbc=c["sbc"], wacc=c["wacc"], g=c["g"],
                   exit_mult=c["exit_mult"], wacc_t_delta=c["wacc_t_delta"], roic_t=c["roic_t"])


def gradient(base: BaseInputs, a: Assumptions) -> tuple[dict[str, float | None], dict[str, float | None]]:
    """-> ({field: dV/dx per unit of x}, {field: d2V/dx2} for CURVED fields). None where the value is not finite."""
    keys = _applicable(a)
    if not keys:
        return {}, {}
    v = value_per_share_batch(base, _perturbed(a, keys))
    v0 = float(v[0])
    grad: dict[str, float | None] = {}
    curv: dict[str, float | None] = {}
    for i, k in enumerate(keys):
        up, dn, h = float(v[1 + 2 * i]), float(v[2 + 2 * i]), STEPS[k]
        ok = np.isfinite([v0, up, dn]).all()
        grad[k] = (up - dn) / (2 * h) if ok else None
        if k in CURVED:
            curv[k] = (up - 2 * v0 + dn) / (h * h) if ok else None
    return grad, curv
