"""FCFF DCF. Array-friendly: every ParamArrays field is a scalar or an (n,) array, no Python loops over draws."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import date

import numpy as np

from app.engine.inputs import BaseInputs
from app.engine.schemas import MIN_SPREAD, Assumptions, Bridge, EarningsPower, ForecastRow, TerminalInfo, ValuationResult


@dataclass
class ParamArrays:
    growth_y1: object
    growth_end: object
    margin_start: object
    margin_target: object
    tax: object
    da_start: object
    da_end: object
    capex_start: object
    capex_end: object
    nwc: object
    sbc: object
    wacc: object
    g: object
    exit_mult: object
    roic_t: object = np.nan  # terminal ROIC; nan = legacy terminal reinvestment (capex>=D&A, NWC)
    wacc_t_delta: object = 0.0  # terminal-stage WACC minus forecast WACC (<= 0: beta mean-reverts at maturity)
    N: int = 10
    converge: int = 5
    growth_hold: int = 0  # years growth stays at growth_y1 before the linear fade starts (competitive advantage period)
    mid_year: bool = True
    sbc_addback: bool = False
    method: str = "gordon"
    growth_path: np.ndarray | None = None  # (N,) or (n,N)


def params_from(a: Assumptions) -> ParamArrays:
    return ParamArrays(
        growth_y1=a.revenue_growth_y1, growth_end=a.terminal_growth if a.revenue_growth_end is None else a.revenue_growth_end,
        margin_start=a.ebit_margin_start, margin_target=a.ebit_margin_target, tax=a.tax_rate,
        da_start=a.da_pct_rev_start, da_end=a.da_pct_rev_end, capex_start=a.capex_pct_rev_start, capex_end=a.capex_pct_rev_end,
        nwc=a.nwc_pct_delta_rev, sbc=a.sbc_pct_rev, wacc=a.wacc, g=a.terminal_growth, exit_mult=a.exit_ebitda_multiple, wacc_t_delta=a.terminal_wacc_delta,
        roic_t=np.nan if a.terminal_roic is None else a.terminal_roic,
        N=a.horizon_years, converge=a.margin_converge_years, growth_hold=a.growth_hold_years, mid_year=a.mid_year, sbc_addback=a.sbc_treatment == "addback",
        method=a.terminal_method, growth_path=None if a.growth_path is None else np.asarray(a.growth_path, float))


def apply_overrides(a: Assumptions, p: ParamArrays, overrides: dict[str, object]) -> ParamArrays:
    """Override assumption fields (scalars or (n,) arrays) on `p`, applying every coupling rule in one place so value(),
    reverse, sensitivity and Monte Carlo agree:
    - terminal_growth also moves growth_end when revenue_growth_end is None (the fade ends at g)
    - revenue_growth_y1 shifts a custom growth_path by the deviation, keeping its shape
    - capex_pct_rev sets the end level and scales the start to keep the start/end shape"""
    kw: dict[str, object] = {}
    for name, x in overrides.items():
        if name == "revenue_growth_y1":
            kw["growth_y1"] = x
            if a.growth_path is not None:
                d = np.atleast_1d(np.asarray(x, float)) - a.revenue_growth_y1
                kw["growth_path"] = np.asarray(a.growth_path, float)[None, :] + d[:, None]
        elif name == "ebit_margin_target":
            kw["margin_target"] = x
        elif name == "wacc":
            kw["wacc"] = x
        elif name == "terminal_growth":
            kw["g"] = x
            if a.revenue_growth_end is None:
                kw["growth_end"] = x
        elif name == "exit_ebitda_multiple":
            kw["exit_mult"] = x
        elif name == "capex_pct_rev":
            ratio = np.asarray(x, float) / a.capex_pct_rev_end if a.capex_pct_rev_end > 0 else None
            kw["capex_end"] = x
            kw["capex_start"] = a.capex_pct_rev_start * ratio if ratio is not None else x
        else:
            raise ValueError(f"unknown override {name}")
    return replace(p, **kw)


_FIELDS = ("growth_y1", "growth_end", "margin_start", "margin_target", "tax", "da_start", "da_end", "capex_start", "capex_end",
           "nwc", "sbc", "wacc", "g", "exit_mult", "wacc_t_delta", "roic_t")


def _col(x):
    return np.atleast_1d(np.asarray(x, dtype=float))[:, None]


def dcf_core(base: BaseInputs, p: ParamArrays, *, detail: bool = False) -> dict[str, np.ndarray]:
    """Returns value_per_share, ev, tv_share, ... shape (n,); detail=True adds (n,N) matrices."""
    with np.errstate(divide="ignore", invalid="ignore"):  # NaN marks invalid cells; callers handle it
        return _dcf_core(base, p, detail)


def _dcf_core(base: BaseInputs, p: ParamArrays, detail: bool) -> dict[str, np.ndarray]:
    N = p.N
    c = {k: _col(getattr(p, k)) for k in _FIELDS}
    n = max(v.shape[0] for v in c.values())
    t = np.arange(1, N + 1, dtype=float)[None, :]
    if p.growth_path is not None:
        gr = np.atleast_2d(p.growth_path).astype(float)
    else:
        h = p.growth_hold
        gr = c["growth_y1"] + (c["growth_end"] - c["growth_y1"]) * np.maximum(t - 1 - h, 0) / max(N - 1 - h, 1)
    rev = base.revenue_ttm * np.cumprod(1 + gr, axis=1)
    prev = np.concatenate([np.full((rev.shape[0], 1), base.revenue_ttm), rev[:, :-1]], axis=1)
    m = c["margin_start"] + (c["margin_target"] - c["margin_start"]) * np.minimum(t / p.converge, 1.0)
    ebit = rev * m
    taxes = np.maximum(ebit, 0.0) * c["tax"]
    nopat = ebit - taxes
    da = (c["da_start"] + (c["da_end"] - c["da_start"]) * t / N) * rev
    capex = (c["capex_start"] + (c["capex_end"] - c["capex_start"]) * t / N) * rev
    dnwc = c["nwc"] * (rev - prev)
    sbc_add = c["sbc"] * rev if p.sbc_addback else np.zeros_like(rev)
    fcff = nopat + da - capex - dnwc + sbc_add
    w = c["wacc"]
    dper = t - 0.5 if p.mid_year else t
    df = (1 + w) ** -dper
    pv = fcff * df

    # terminal year N+1 (normalised: same margin, capex never below D&A)
    revN = rev[:, -1:]
    revT = revN * (1 + c["g"])
    ebitT = revT * m[:, -1:]
    nopatT = ebitT - np.maximum(ebitT, 0.0) * c["tax"]
    fcff_legacy = (nopatT + c["da_end"] * revT - np.maximum(c["capex_end"], c["da_end"]) * revT
                   - c["nwc"] * (revT - revN) + (c["sbc"] * revT if p.sbc_addback else 0.0))
    # ROIC-linked terminal (Damodaran): reinvestment rate = g / ROIC, so growth is never free
    fcffT = np.where(np.isnan(c["roic_t"]) | (nopatT <= 0), fcff_legacy,
                     nopatT * (1 - c["g"] / np.where(np.isnan(c["roic_t"]), 1.0, c["roic_t"])) + (c["sbc"] * revT if p.sbc_addback else 0.0))
    wt = w + c["wacc_t_delta"]  # terminal-stage discount rate; the explicit period and the PV of TV still use w
    spread = wt - c["g"]
    half = (1 + w) ** 0.5 if p.mid_year else 1.0
    tv_g = np.where(spread >= MIN_SPREAD, fcffT / np.where(spread >= MIN_SPREAD, spread, 1.0) * half, np.nan)
    ebitda_N = ebit[:, -1:] + da[:, -1:]
    tv_x = ebitda_N * c["exit_mult"]
    tv = tv_g if p.method == "gordon" else tv_x
    pv_tv = tv * (1 + w) ** -N
    sum_pv = pv.sum(axis=1, keepdims=True)
    ev = sum_pv + pv_tv
    # pension deficits are debt-like but tax-deductible when funded: deduct them after tax (#85)
    equity = (ev - base.debt - base.leases - base.minorities - base.preferred + base.cash + base.equity_investments
              - base.pension_deficit * (1 - c["tax"]))
    out = {
        "value_per_share": (equity / base.diluted_shares)[:, 0], "ev": ev[:, 0], "equity": equity[:, 0],
        "tv_share": (pv_tv / ev)[:, 0], "sum_pv": sum_pv[:, 0], "pv_tv": pv_tv[:, 0], "tv_gordon": tv_g[:, 0],
        "tv_exit": tv_x[:, 0], "tv_used": tv[:, 0], "fcff_terminal": fcffT[:, 0],
        # only meaningful for a positive Gordon TV over positive EBITDA (else -inf at EBITDA 0, or +x from two negatives)
        "implied_exit_multiple": np.where((ebitda_N > 0) & (tv_g > 0), tv_g / np.where(ebitda_N > 0, ebitda_N, 1.0), np.nan)[:, 0],
    }
    T = tv_x / half
    fcffN = fcff[:, -1:]
    den = T + fcffN
    out["implied_growth"] = np.where((fcffN > 0) & (den != 0), (T * w - fcffN) / np.where(den != 0, den, 1.0), np.nan)[:, 0]  # approximation (uses FCFF_N)
    # an override the active method ignores (e.g. exit multiples under Gordon) must still give one row per input row
    out = {k: np.broadcast_to(v, (n,)).copy() if v.shape[0] != n else v for k, v in out.items()}
    if detail:
        out.update(rev=rev, growth=gr, margin=m, ebit=ebit, taxes=taxes, nopat=nopat, da=da, capex=capex, dnwc=dnwc,
                   sbc_add=sbc_add, fcff=fcff, dper=np.broadcast_to(dper, rev.shape), df=df, pv=pv,
                   rev_terminal=revT[:, 0], ebit_terminal=ebitT[:, 0], da_terminal=(c["da_end"] * revT)[:, 0])
    return out


def _finite(x: float) -> float | None:
    """Optional outputs: JSON (allow_nan=False) cannot carry NaN or inf, so those become None."""
    return x if math.isfinite(x) else None


def value_per_share_batch(base: BaseInputs, p: ParamArrays) -> np.ndarray:
    return dcf_core(base, p)["value_per_share"]


def value(base: BaseInputs, a: Assumptions, *, reverse: bool = True, as_of: date | None = None, gradient: bool = False) -> ValuationResult:
    from app.engine.reverse import solve_all  # local import: reverse imports dcf

    r = dcf_core(base, params_from(a), detail=True)
    g = lambda k: float(r[k][0])  # noqa: E731
    N = a.horizon_years
    rows = []
    for i in range(N):
        rows.append(ForecastRow(
            year_index=i + 1, fiscal_year=base.fiscal_year_end + i + 1, revenue=float(r["rev"][0, i]), growth=float(r["growth"][0, i]),
            ebit_margin=float(r["margin"][0, i]), ebit=float(r["ebit"][0, i]), taxes=float(r["taxes"][0, i]), nopat=float(r["nopat"][0, i]),
            da=float(r["da"][0, i]), capex=float(r["capex"][0, i]), delta_nwc=float(r["dnwc"][0, i]), sbc_addback=float(r["sbc_add"][0, i]),
            fcff=float(r["fcff"][0, i]), discount_period=float(r["dper"][0, i]), discount_factor=float(r["df"][0, i]), pv_fcff=float(r["pv"][0, i])))
    revT = g("rev_terminal")
    ebitT = g("ebit_terminal")
    term_row = ForecastRow(
        year_index=N + 1, fiscal_year=base.fiscal_year_end + N + 1, revenue=revT, growth=a.terminal_growth, ebit_margin=float(r["margin"][0, -1]),
        ebit=ebitT, taxes=max(ebitT, 0) * a.tax_rate, nopat=ebitT - max(ebitT, 0) * a.tax_rate, da=g("da_terminal"),
        capex=(max(a.capex_pct_rev_end, a.da_pct_rev_end) * revT if a.terminal_roic is None or ebitT <= 0
               else g("da_terminal") + ebitT * (1 - a.tax_rate) * a.terminal_growth / a.terminal_roic),  # net capex = reinvestment (NWC folded in)
        delta_nwc=a.nwc_pct_delta_rev * (revT - float(r["rev"][0, -1])) if a.terminal_roic is None or ebitT <= 0 else 0.0,
        sbc_addback=a.sbc_pct_rev * revT if a.sbc_treatment == "addback" else 0.0, fcff=g("fcff_terminal"),
        discount_period=None, discount_factor=None, pv_fcff=None)  # the terminal PV is terminal.pv_tv
    vps, eq, ev = g("value_per_share"), g("equity"), g("ev")
    implied_ronic = None
    wt = a.wacc + a.terminal_wacc_delta  # terminal-stage discount rate
    if a.terminal_method == "gordon" and term_row.nopat > 0:
        reinvest = term_row.capex - term_row.da + term_row.delta_nwc
        if reinvest > 0 and a.terminal_growth != 0:
            implied_ronic = a.terminal_growth * term_row.nopat / reinvest
    tvg = g("tv_gordon")
    warnings = list(base.warnings)
    share = g("tv_share")
    if share > 0.75:
        warnings.append(f"Terminal value is {share:.0%} of enterprise value (>75%): the result leans on terminal assumptions")
    if g("fcff_terminal") <= 0:
        warnings.append("Terminal-year FCFF is not positive; Gordon terminal value is not meaningful")
    if eq <= 0:
        warnings.append("Equity value is not positive")
    if base.price is None:
        warnings.append("No market price available")
    if a.terminal_method == "exit_multiple":
        if a.wacc - a.terminal_growth < MIN_SPREAD:
            warnings.append("WACC is within 0.5 pt of terminal growth (only used for the implied-growth cross-check)")
        if a.terminal_growth > a.risk_free:
            warnings.append("terminal_growth exceeds the risk-free rate (cross-check only)")
    if a.terminal_method == "gordon" and term_row.nopat > 0 and a.terminal_growth > 0:
        if implied_ronic is None:
            warnings.append(f"Terminal growth of {a.terminal_growth:.1%} comes with no net reinvestment: the terminal value assumes growth is free "
                            "(an unbounded return on new capital); set a terminal ROIC to charge for it")
        elif implied_ronic > 3 * wt:
            warnings.append(f"Terminal year implies a {implied_ronic:.0%} return on new capital, over 3x the {wt:.1%} discount rate: "
                            "growth is nearly free in the terminal value; consider a lower terminal ROIC")
    if a.wacc < 0.06 and a.wacc_override is None:
        warnings.append("Computed WACC is below 6%; consider a higher discount rate")
    price = base.price
    res = ValuationResult(
        ticker=base.ticker, as_of=as_of or date.today(), wacc=a.wacc, terminal_growth=a.terminal_growth, terminal_method=a.terminal_method,
        forecast=rows, forecast_terminal=term_row, sum_pv_fcff=g("sum_pv"),
        terminal=TerminalInfo(method=a.terminal_method, tv_gordon=_finite(tvg), tv_exit=g("tv_exit"), tv_used=g("tv_used"),
                              implied_exit_multiple=_finite(g("implied_exit_multiple")), implied_growth=_finite(g("implied_growth")),
                              pv_tv=g("pv_tv"), tv_share_of_ev=_finite(share) if abs(ev) > 1e-9 else None,
                              implied_ronic=_finite(implied_ronic) if implied_ronic is not None else None),
        enterprise_value=ev,
        bridge=Bridge(debt=base.debt, leases=base.leases, minorities=base.minorities, preferred=base.preferred,
                      cash_and_investments=base.cash, equity_investments=base.equity_investments,
                      pension_deficit_after_tax=base.pension_deficit * (1 - a.tax_rate), net_adjustments=eq - ev),
        equity_value=eq, diluted_shares=base.diluted_shares, value_per_share=vps, price=price,
        upside=(vps / price - 1) if price else None, margin_of_safety=(1 - price / vps) if price and vps > 0 else None,
        warnings=warnings)
    res.epv = earnings_power(base, a, net_adjustments=eq - ev, value_per_share=vps)
    if reverse and price:
        res.reverse = solve_all(base, a)
    if gradient:
        from app.engine.gradient import gradient as grad  # local import: gradient imports dcf
        res.gradient, res.curvature = grad(base, a)
    return res


def earnings_power(base: BaseInputs, a: Assumptions, *, net_adjustments: float, value_per_share: float) -> EarningsPower | None:
    """Greenwald earnings-power value: normalised NOPAT / WACC, no growth (#87).

    Normalised EBIT = TTM revenue x median EBIT margin of the last seven fiscal years, plus the lease interest add-back
    (leases are debt in the bridge, ADR 009). Maintenance capex is taken as equal to D&A, the standard simplification,
    so no further adjustment. The firm value goes through the same EV -> equity bridge as the DCF.
    """
    if base.norm_margin is None or a.wacc <= 0 or base.diluted_shares <= 0:
        return None
    ebit = base.revenue_ttm * base.norm_margin + base.leases * a.cost_of_debt_pretax
    nopat = ebit * (1 - a.tax_rate)
    if nopat <= 0:
        return None
    firm = nopat / a.wacc
    eps = (firm + net_adjustments) / base.diluted_shares
    price = base.price
    return EarningsPower(norm_margin=base.norm_margin, nopat_norm=nopat, epv_firm=firm, epv_per_share=eps,
                         growth_value_per_share=value_per_share - eps,
                         price_growth_share=(price - eps) / price if price else None)
