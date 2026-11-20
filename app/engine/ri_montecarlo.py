"""Monte Carlo for residual income: same copula, constraints (Ke - g >= 1 pt, g <= rf), tornado and breakevens as montecarlo.py."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
from scipy import stats

from app.engine.montecarlo import MC_SPREAD, PCTS, sample
from app.engine.residual_income import RIAssumptions, RIBase, RIParams, bv0_of, params_from, reverse_ri, ri_core
from app.engine.schemas import MCConfig, MCCorrelation, MCHistogram, MCResult, MCTornadoRow, MCVariable

_ATTR = {"roe_start": "roe_start", "roe_end": "roe_end", "payout": "payout", "cost_of_equity": "ke", "terminal_growth": "g"}


def default_config(a: RIAssumptions) -> MCConfig:
    v = [
        MCVariable(name="roe_start", center=a.roe_start, sd=0.02, min=-0.30, max=0.40),
        MCVariable(name="roe_end", center=a.roe_end, sd=0.02, min=-0.10, max=0.40),
        MCVariable(name="cost_of_equity", center=a.cost_of_equity, sd=0.01, min=0.04, max=0.25),
        MCVariable(name="terminal_growth", center=a.terminal_growth, sd=0.005, min=-0.02, max=min(a.risk_free, 0.06)),
        MCVariable(name="payout", center=a.payout, sd=0.10, min=0.0, max=0.95),
    ]
    corr = [MCCorrelation(a="roe_start", b="roe_end", rho=0.6), MCCorrelation(a="cost_of_equity", b="terminal_growth", rho=0.4)]
    return MCConfig(variables=v, correlations=corr)


def _valid(a: RIAssumptions, d: dict[str, np.ndarray], n: int) -> np.ndarray:
    ke = d.get("cost_of_equity", np.full(n, a.cost_of_equity))
    g = d.get("terminal_growth", np.full(n, a.terminal_growth))
    return (ke - g >= MC_SPREAD - 1e-12) & (g <= a.risk_free)


def _apply(p: RIParams, d: dict[str, np.ndarray]) -> RIParams:
    return replace(p, **{_ATTR[k]: x for k, x in d.items() if k in _ATTR})


def run(base: RIBase, a: RIAssumptions, n: int = 10000, seed: int = 42, cfg: MCConfig | None = None, breakeven: bool = True) -> MCResult:
    cfg = cfg or default_config(a)
    p0, bv0 = params_from(a), bv0_of(base, a)
    rng = np.random.default_rng(seed)
    pin = {"roe_start": a.roe_start, "roe_end": a.roe_end, "payout": a.payout, "cost_of_equity": a.cost_of_equity, "terminal_growth": a.terminal_growth}
    d, rej = sample(a, cfg, n, rng, valid=_valid, pin=pin)
    out = ri_core(bv0, _apply(p0, d))
    vals = out["value_per_share"]
    cur = float(ri_core(bv0, p0)["value_per_share"][0])
    price = base.price
    pct = {k: float(np.percentile(vals, q)) for k, q in PCTS.items()}
    lo, hi = np.percentile(vals, [1, 99])
    if hi <= lo:
        hi = lo + 1.0
    counts, edges = np.histogram(np.clip(vals, lo, hi), bins=40, range=(lo, hi))

    rows, rho = [], []
    for v in cfg.variables:
        li, hi_in = (v.center - v.sd, v.center + v.sd) if v.dist == "normal" else (v.low, v.high)
        res = []
        for x in (li, hi_in):
            dd = {v.name: np.array([float(np.clip(x, -np.inf if v.min is None else v.min, np.inf if v.max is None else v.max))])}
            if not _valid(a, dd, 1)[0]:  # infeasible swing: clip to the feasible edge
                if v.name == "cost_of_equity":
                    dd[v.name] = np.array([a.terminal_growth + MC_SPREAD])
                elif v.name == "terminal_growth":
                    dd[v.name] = np.array([min(a.risk_free, a.cost_of_equity - MC_SPREAD)])
            res.append(float(ri_core(bv0, _apply(p0, dd))["value_per_share"][0]))
        r = float(stats.spearmanr(d[v.name], vals).statistic) if np.std(d[v.name]) > 0 else 0.0
        rho.append(r)
        rows.append((v, li, hi_in, res[0], res[1], r))
    tot = sum(r * r for r in rho) or 1.0
    tornado = sorted((MCTornadoRow(variable=v.name, low_input=float(li), high_input=float(hi_in), low_value=lv, high_value=hv, spearman=r,
                                   variance_share=r * r / tot) for v, li, hi_in, lv, hv, r in rows),
                     key=lambda t: -abs(t.high_value - t.low_value))
    warnings = []
    mts = float(np.nanmedian(out["tv_share"])) if np.isfinite(out["tv_share"]).any() else None
    if mts is not None and mts > 0.75:
        warnings.append(f"Median terminal value share is {mts:.0%}: the distribution mostly reflects terminal assumptions")
    if rej > 0.05:
        warnings.append(f"{rej:.0%} of first-pass draws violated Ke - g >= 1 pt (or g <= risk-free) and were redrawn")
    if price is None:
        warnings.append("No market price available: probability and percentile vs price are omitted")
    return MCResult(
        n=n, seed=seed, price=price, current_value=cur, mean=float(vals.mean()), std=float(vals.std()), percentiles=pct,
        prob_above_price=float((vals > price).mean()) if price else None,
        expected_return=float(vals.mean() / price - 1) if price else None,
        price_percentile=float((vals < price).mean()) if price else None,
        histogram=MCHistogram(edges=[float(e) for e in edges], counts=[int(c) for c in counts]), tornado=tornado,
        rejection_rate=rej, median_tv_share=mts, breakeven=reverse_ri(base, a) if (breakeven and price) else None, config=cfg, warnings=warnings)
