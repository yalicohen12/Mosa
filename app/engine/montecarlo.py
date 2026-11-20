"""Monte Carlo over the DCF: correlated draws (Gaussian copula), constraints, percentiles, tornado. Vectorised via dcf_core."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
from scipy import stats

from app.engine.dcf import ParamArrays, dcf_core, params_from, value_per_share_batch
from app.engine.inputs import BaseInputs
from app.engine.reverse import solve_all
from app.engine.schemas import (MIN_SPREAD, Assumptions, MCConfig, MCCorrelation, MCHistogram, MCResult, MCTornadoRow, MCVariable)

MC_SPREAD = 0.01  # reject draws with WACC - g below 1 pt (stricter than the 0.5 pt validation floor)
PCTS = {"p5": 5, "p10": 10, "p25": 25, "p50": 50, "p75": 75, "p90": 90, "p95": 95}


def default_config(a: Assumptions) -> MCConfig:
    """Distributions centred on the assumptions. Widths are judgement defaults (spec Q8): the UI exposes them."""
    gordon = a.terminal_method == "gordon"
    v = [
        MCVariable(name="revenue_growth_y1", center=a.revenue_growth_y1, sd=0.04, min=-0.30, max=0.60),
        MCVariable(name="ebit_margin_target", center=a.ebit_margin_target, sd=max(0.02, 0.10 * abs(a.ebit_margin_target)), min=-0.50, max=0.80),
        MCVariable(name="wacc", center=a.wacc, sd=0.01, min=0.04, max=0.25),
        MCVariable(name="capex_pct_rev", center=a.capex_pct_rev_end, sd=max(0.005, 0.15 * a.capex_pct_rev_end), min=0.0, max=0.40),
    ]
    v.insert(3, MCVariable(name="terminal_growth", center=a.terminal_growth, sd=0.005, min=-0.02, max=min(a.risk_free, 0.06)) if gordon else
            MCVariable(name="exit_ebitda_multiple", center=a.exit_ebitda_multiple, sd=max(1.0, 0.15 * a.exit_ebitda_multiple), min=2.0, max=40.0))
    names = {x.name for x in v}
    corr = [MCCorrelation(a="revenue_growth_y1", b="ebit_margin_target", rho=0.4),
            MCCorrelation(a="wacc", b=("terminal_growth" if gordon else "exit_ebitda_multiple"), rho=0.4 if gordon else -0.4),
            MCCorrelation(a="revenue_growth_y1", b="capex_pct_rev", rho=0.3)]
    return MCConfig(variables=v, correlations=[c for c in corr if c.a in names and c.b in names])


def _corr_matrix(cfg: MCConfig) -> np.ndarray:
    names = [v.name for v in cfg.variables]
    c = np.eye(len(names))
    for r in cfg.correlations:
        if r.a in names and r.b in names and r.a != r.b:
            i, j = names.index(r.a), names.index(r.b)
            c[i, j] = c[j, i] = r.rho
    return c


def _ppf(var: MCVariable, u: np.ndarray) -> np.ndarray:
    u = np.clip(u, 1e-9, 1 - 1e-9)
    if var.dist == "normal":
        x = var.center + var.sd * stats.norm.ppf(u)
    else:
        c = (var.center - var.low) / (var.high - var.low)
        x = stats.triang.ppf(u, c, loc=var.low, scale=var.high - var.low)
    lo = -np.inf if var.min is None else var.min
    hi = np.inf if var.max is None else var.max
    return np.clip(x, lo, hi)


def _apply(a: Assumptions, p: ParamArrays, draws: dict[str, np.ndarray]) -> ParamArrays:
    kw = {}
    for name, x in draws.items():
        if name == "revenue_growth_y1":
            kw["growth_y1"] = x
            if a.growth_path is not None:  # custom path: the draw shifts the whole path, keeping its shape
                gp = np.asarray(a.growth_path, float)
                kw["growth_path"] = gp[None, :] + (x - a.revenue_growth_y1)[:, None]  # draws are centred on revenue_growth_y1, so shift by the deviation
        elif name == "ebit_margin_target":
            kw["margin_target"] = x
        elif name == "wacc":
            kw["wacc"] = x
        elif name == "terminal_growth":
            kw["g"] = x
            if a.revenue_growth_end is None:  # growth fades to terminal growth, so it follows the draw
                kw["growth_end"] = x
        elif name == "exit_ebitda_multiple":
            kw["exit_mult"] = x
        elif name == "capex_pct_rev":
            ratio = x / a.capex_pct_rev_end if a.capex_pct_rev_end > 0 else None
            kw["capex_end"] = x
            kw["capex_start"] = a.capex_pct_rev_start * ratio if ratio is not None else x  # keep the start/end shape
    return replace(p, **kw)


def _valid(a: Assumptions, draws: dict[str, np.ndarray], n: int) -> np.ndarray:
    w = draws.get("wacc", np.full(n, a.wacc))
    g = draws.get("terminal_growth", np.full(n, a.terminal_growth))
    ok = np.ones(n, bool)
    if a.terminal_method == "gordon":
        # the Gordon TV discounts at the terminal-stage rate (wacc + terminal_wacc_delta, delta <= 0), so the
        # spread must hold there too; dcf_core returns NaN below MIN_SPREAD and one NaN draw breaks the histogram
        ok &= (w + a.terminal_wacc_delta - g >= MC_SPREAD) & (g <= a.risk_free)
    return ok


def sample(a, cfg: MCConfig, n: int, rng: np.random.Generator, valid=None, pin: dict | None = None) -> tuple[dict[str, np.ndarray], float]:
    """Correlated draws satisfying the constraints; redraws rejected rows (up to 8 rounds). -> (draws, first-pass rejection rate).
    `valid(a, draws, n)` and `pin` (last-resort values per variable) default to the DCF ones; the RI model passes its own."""
    valid = valid or _valid
    chol = np.linalg.cholesky(_corr_matrix(cfg))  # raises LinAlgError if the matrix is not positive definite

    def draw(m: int) -> dict[str, np.ndarray]:
        u = stats.norm.cdf(rng.standard_normal((m, len(cfg.variables))) @ chol.T)
        return {v.name: _ppf(v, u[:, i]) for i, v in enumerate(cfg.variables)}

    d = draw(n)
    ok = valid(a, d, n)
    rejection = 1 - ok.mean()
    for _ in range(8):
        if ok.all():
            break
        bad = np.flatnonzero(~ok)
        nd = draw(len(bad))
        good = valid(a, nd, len(bad))
        for k in d:
            d[k][bad[good]] = nd[k][good]
        ok[bad[good]] = True
    if not ok.all():  # last resort: pin the leftovers to the current assumptions
        base = pin or {"revenue_growth_y1": a.revenue_growth_y1, "ebit_margin_target": a.ebit_margin_target, "wacc": a.wacc,
                "terminal_growth": a.terminal_growth, "exit_ebitda_multiple": a.exit_ebitda_multiple, "capex_pct_rev": a.capex_pct_rev_end}
        for k in d:
            d[k][~ok] = base[k]
    return d, float(rejection)


def run(base: BaseInputs, a: Assumptions, cfg: MCConfig | None = None, n: int = 10000, seed: int = 42, breakeven: bool = True) -> MCResult:
    if hasattr(a, "roe_end"):  # residual-income assumptions: dispatch to the RI model
        from app.engine.ri_montecarlo import run as ri_run
        return ri_run(base, a, n, seed, cfg, breakeven)
    cfg = cfg or default_config(a)
    p0 = params_from(a)
    rng = np.random.default_rng(seed)
    d, rej = sample(a, cfg, n, rng)
    out = dcf_core(base, _apply(a, p0, d))
    vals = out["value_per_share"]
    cur = float(dcf_core(base, p0)["value_per_share"][0])
    price = base.price
    pct = {k: float(np.percentile(vals, q)) for k, q in PCTS.items()}
    lo, hi = np.percentile(vals, [1, 99])
    if hi <= lo:
        hi = lo + 1.0
    counts, edges = np.histogram(np.clip(vals, lo, hi), bins=40, range=(lo, hi))

    # tornado: one variable at a time at center -/+ 1 sd (triangular: low/high), others at center; plus rank correlation
    rows = []
    rho = []
    for v in cfg.variables:
        li, hi_in = (v.center - v.sd, v.center + v.sd) if v.dist == "normal" else (v.low, v.high)
        res = []
        for x in (li, hi_in):
            dd = {v.name: np.array([float(np.clip(x, -np.inf if v.min is None else v.min, np.inf if v.max is None else v.max))])}
            if not _valid(a, dd, 1)[0]:  # an infeasible swing (e.g. WACC too close to g): clip to the feasible edge
                if v.name == "wacc":
                    dd[v.name] = np.array([a.terminal_growth + MC_SPREAD - a.terminal_wacc_delta])
                elif v.name == "terminal_growth":
                    dd[v.name] = np.array([min(a.risk_free, a.wacc + a.terminal_wacc_delta - MC_SPREAD)])
            res.append(float(value_per_share_batch(base, _apply(a, p0, dd))[0]))
        r = float(np.nan_to_num(stats.spearmanr(d[v.name], vals).statistic)) if np.std(d[v.name]) > 0 and np.std(vals) > 0 else 0.0
        rho.append(r)
        rows.append((v, li, hi_in, res[0], res[1], r))
    tot = sum(r * r for r in rho)
    tot = tot if tot > 0 else 1.0
    tornado = sorted((MCTornadoRow(variable=v.name, low_input=float(li), high_input=float(hi_in), low_value=lv, high_value=hv, spearman=r,
                                   variance_share=r * r / tot) for v, li, hi_in, lv, hv, r in rows),
                     key=lambda t: -abs(t.high_value - t.low_value))
    warnings = []
    mts = float(np.nanmedian(out["tv_share"])) if np.isfinite(out["tv_share"]).any() else None
    if mts is not None and mts > 0.75:
        warnings.append(f"Median terminal value share is {mts:.0%}: the distribution mostly reflects terminal assumptions")
    if rej > 0.05:
        warnings.append(f"{rej:.0%} of first-pass draws violated WACC - g >= 1 pt (or g <= risk-free) and were redrawn")
    if price is None:
        warnings.append("No market price available: probability and percentile vs price are omitted")
    return MCResult(
        n=n, seed=seed, price=price, current_value=cur, mean=float(vals.mean()), std=float(vals.std()), percentiles=pct,
        prob_above_price=float((vals > price).mean()) if price else None,
        expected_return=float(vals.mean() / price - 1) if price else None,
        price_percentile=float((vals < price).mean()) if price else None,
        histogram=MCHistogram(edges=[float(e) for e in edges], counts=[int(c) for c in counts]), tornado=tornado,
        rejection_rate=rej, median_tv_share=mts, breakeven=solve_all(base, a) if (breakeven and price) else None, config=cfg, warnings=warnings)
