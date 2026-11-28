"""History-based default assumptions (spec section 3) and bear/base/bull presets. Defaults are suggestions, not truth."""
from __future__ import annotations

import statistics
from dataclasses import dataclass

from app.engine.credit import LARGE_FIRM_TABLE, SPREADS_AS_OF, synthetic_rating
from app.engine.fundamentals import Fundamentals, PeriodData, build_ttm
from app.engine.inputs import BaseInputs
from app.engine.roic import roic_tree
from app.engine.schemas import LIMITS, MIN_SPREAD, Assumptions, ScenarioSet


@dataclass
class MacroInputs:
    risk_free: float
    erp: float
    beta_adjusted: float | None = None
    industry_beta: float | None = None  # Damodaran UNLEVERED beta; relevered to the company's D/E in derive_assumptions
    industry_ev_ebitda: float | None = None
    damodaran_asof: str | None = None  # ISO date of the Damodaran tables (erp.csv year, published 1 Jan); feeds `damodaran:<table>:<date>` provenance


BREAKEVEN = 0.02  # target margins below this count as loss-making; low but steady margins (WMT 4%, COST 4%) keep their own
LOSS_MAKER_TARGET = 0.10  # placeholder target EBIT margin for companies with no profitable history


# SIC ranges of strongly cyclical industries: oil/gas and mining, chemicals (ex pharma), refining, metals, semis and equipment, autos, shipping
CYCLICAL_SIC = [(1000, 1499), (2800, 2829), (2860, 2899), (2900, 2999), (3300, 3399), (3550, 3559), (3572, 3572), (3670, 3679), (3710, 3719), (4400, 4499)]


CYCLICAL_GROWTH_CAP = 0.15  # placeholders, not data: see docs/models/dcf-fcff.md
COMMODITY_MARGIN_YEARS = 3  # commodity margin target = median of the latest N fiscal years
COMMODITY_SIC = [(1000, 1499), (2900, 2999)]  # oil/gas, mining, refining: revenue follows price, not volume
COMMODITY_GROWTH_CAP = 0.04  # placeholder ~ nominal GDP: the 5y CAGR starts at the 2020 trough
SECULAR_CAGR = 0.25  # placeholder: above this (and always profitable) a cyclical-SIC name is not treated as cyclical
CYCLICAL_PEAK_CONVERGE = 3  # years for a peak margin to fall to target (default 5)


# PLACEHOLDERS (judgement, not calibrated; see docs/models/default-assumptions.md section 6d)
DEFAULTS_VERSION = 2  # bump when the default rules change: stored value histories computed under an older version are recomputed
TERMINAL_BETA = 1.0  # a firm in stable growth looks like the market: betas on either side of this revert to it in the terminal stage only
BETA_REGRESSION_WEIGHT = 2 / 3  # Damodaran-style blend: own Blume-adjusted regression beta x 2/3 + industry unlevered beta (relevered) x 1/3
TERMINAL_GROWTH_CAP = 0.03  # terminal g <= min(rf - 0.25%, 3%): a perpetuity cannot outgrow the economy
TERMINAL_GROWTH_SHRINKING = 0.02  # ... and <= 2% when the 5y revenue CAGR is negative
MARGIN_DISTORTION = 0.08  # TTM EBIT margin this far below the 3-fiscal-year median (non-cyclicals) = one-off charges, not the run-rate
TERMINAL_ROIC_SPREAD = 0.03  # terminal ROIC <= WACC + 3 pts: durable but not unlimited excess returns
TERMINAL_ROIC_PREMIUM_SHARE = 0.5  # premium = half of the excess of the 3y median ROIC over WACC (capped at TERMINAL_ROIC_SPREAD); none without 3 years


def is_cyclical(sic: int | None) -> bool:
    return sic is not None and any(lo <= sic <= hi for lo, hi in CYCLICAL_SIC)


def is_utility(sic: int | None) -> bool:  # electric/gas/water utilities: rate-base growth keeps capex above D&A
    return sic is not None and 4900 <= sic <= 4999


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def _ratio(num, den):
    return None if num is None or not den else num / den


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None

SHARE_STEP, REV_DROP = 0.15, 0.25  # q/q thresholds for the separation warning


def derive_assumptions(f: Fundamentals, macro: MacroInputs, base: BaseInputs) -> tuple[Assumptions, dict[str, str], list[dict], tuple[float, float] | None]:
    """-> (base Assumptions, provenance per field, data-quality notes [{field,severity,msg}], (bear, bull) target margins for cyclicals else None)."""
    prov: dict[str, str] = {}
    dq: list[dict] = []
    note = lambda field, msg, sev="warn": dq.append({"field": field, "severity": sev, "msg": msg})  # noqa: E731
    fy = [p for p in f.annual if p.income.revenue][-6:]
    last3 = fy[-3:]
    ttm = f.ttm or (fy[-1] if fy else None)
    rf = macro.risk_free

    # corporate action / separation guard: big q/q steps in shares or revenue make TTM revenue and share count inconsistent
    qs = [q.income for q in f.quarterly[-6:]]
    for x, y in zip(qs, qs[1:]):
        if (x.diluted_shares and y.diluted_shares and abs(y.diluted_shares / x.diluted_shares - 1) > SHARE_STEP) or \
           (x.revenue and y.revenue and y.revenue / x.revenue - 1 < -REV_DROP):
            note("diluted_shares", "diluted shares or quarterly revenue jumped between recent quarters: spin-off, separation or other corporate action suspected; "
                 "TTM revenue, share count and net debt may be on different bases, so the valuation is unreliable", "critical")
            break

    # --- discount-rate inputs first: cost of debt feeds the lease interest add-back used for margins
    debts = [p.balance.total_debt for p in fy[-3:] if p.balance.total_debt is not None]
    avg_debt = _mean(debts + ([ttm.balance.total_debt] if ttm and ttm.balance.total_debt is not None else []))
    interest = ttm.income.interest_expense if ttm else None
    kd_raw = _ratio(interest, avg_debt)  # historical coupon: shown as a cross-check only
    # market cost of debt (#318): rf + default spread of the synthetic rating implied by interest coverage
    int_src = "TTM"
    if not interest:  # some filers stop tagging interest (AAPL after FY2023): use the latest fiscal year that has it
        recent = fy[-2:]  # an older figure is stale: debt and rates move (GM's last tagged interest is FY2020)
        past = [p for p in recent if p.income.interest_expense]
        if past:
            interest, int_src = past[-1].income.interest_expense, f"FY{past[-1].period.fiscal_year}"
    # through-cycle coverage, as rating agencies look at it: average EBIT of the last three fiscal years. A single trough
    # year (2020) would otherwise rate a solid issuer CCC and push its WACC to 13%
    ebits = [p.income.ebit for p in fy[-3:] if p.income.ebit is not None]
    ebit_now = _mean(ebits) if ebits else (ttm.income.ebit if ttm else None)
    if not avg_debt:
        kd, prov["cost_of_debt_pretax"] = rf + 0.015, "no debt reported: risk-free + 1.5% (debt weight is ~0, so it barely matters)"
    elif interest and interest > 0 and ebit_now is not None and ebit_now <= 0:
        # coverage is meaningless for a loss-maker (it would read as D, a 19% spread, for BA or INTC, which still borrow
        # at investment-grade or high-yield rates): assume a mid high-yield B spread instead and say so
        rating, spread = "B", dict((r, s) for _, r, s in LARGE_FIRM_TABLE)["B"]
        kd = rf + spread
        prov["cost_of_debt_pretax"] = (f"3-year average EBIT is not positive, so interest coverage is not meaningful: risk-free {rf:.2%} + "
                                       f"{spread:.2%} ({rating} spread, assumed; override if the company's actual borrowing rate is known)")
    elif interest and interest > 0 and ebit_now is not None:
        cov = ebit_now / interest
        rating, spread = synthetic_rating(cov)
        kd = rf + spread
        prov["cost_of_debt_pretax"] = (f"risk-free {rf:.2%} + {spread:.2%} default spread for a synthetic {rating} rating "
                                       f"(interest coverage {cov:.1f}x = 3-year average EBIT / {int_src} interest; Damodaran table {SPREADS_AS_OF})"
                                       + (f"; historical interest / debt {kd_raw:.1%}" if kd_raw is not None else ""))
    else:
        rating, spread = "BBB", dict((r, s) for _, r, s in LARGE_FIRM_TABLE)["BBB"]
        kd = rf + spread
        prov["cost_of_debt_pretax"] = f"no interest expense reported: risk-free {rf:.2%} + {spread:.2%} ({rating} spread, assumed)"

    # lease treatment (ADR 009): leases are debt in the bridge, so add the lease interest back to EBIT
    lease_adj = base.leases * kd  # $M; ponytail: approximates the interest part of operating lease cost
    lease_pct = lease_adj / base.revenue_ttm if base.revenue_ttm else 0.0
    if base.leases:
        note("ebit_margin", "lease interest approximated as lease liability x cost of debt and added back to EBIT (lease_interest_approx)", "info")

    # --- growth
    cagr = None
    k = 5 if len(fy) >= 6 else 3 if len(fy) >= 4 else 0
    if k:
        r0, r1 = fy[-k - 1].income.revenue, fy[-1].income.revenue
        if r0 and r1 and r1 / r0 > 0:  # a non-positive ratio has no real k-th root (Python returns a complex number)
            cagr, label = (r1 / r0) ** (1 / k) - 1, f"{k}y CAGR"
        else:
            note("revenue_growth_y1", f"{k}y revenue CAGR undefined (non-positive revenue in history); using recent growth only")
    prev = build_ttm(f.quarterly[-8:-4]) if len(f.quarterly) >= 8 else None
    yoy = _ratio(ttm.income.revenue, prev.income.revenue) - 1 if ttm and prev and prev.income.revenue and ttm.income.revenue is not None else None
    cyc = is_cyclical(f.sic)
    if cyc and cagr is not None and cagr > SECULAR_CAGR and all(p.income.revenue and p.income.ebit is not None and p.income.ebit / p.income.revenue > 0 for p in fy):
        # secular grower in a cyclical SIC (e.g. NVDA): profitable every year and compounding fast, so a through-cycle mean would understate it
        cyc = False
        note("revenue_growth_y1", f"SIC {f.sic} is cyclical but 5y CAGR {cagr:.0%} with profit every year: treated as a secular grower", "info")
    if cyc and cagr is not None:
        g1 = cagr
        prov["revenue_growth_y1"] = f"{label} {cagr:.1%} (cyclical industry: single-year growth ignored)"
    elif cagr is not None and yoy is not None and yoy > 3 * max(cagr, 0.05):
        # yoy far above trend = rebound from a trough, not a growth rate to compound
        g1 = cagr
        prov["revenue_growth_y1"] = f"{label} {cagr:.1%} (TTM yoy {yoy:.1%} ignored: >3x trend, likely a rebound)"
        note("revenue_growth_y1", f"TTM growth {yoy:.0%} is >3x the {label}; default uses the {label} only")
    elif cagr is not None and yoy is not None:
        g1, prov["revenue_growth_y1"] = 0.6 * cagr + 0.4 * yoy, f"0.6 x {label} {cagr:.1%} + 0.4 x TTM yoy {yoy:.1%}"
    elif yoy is not None or cagr is not None:
        g1 = yoy if yoy is not None else cagr
        prov["revenue_growth_y1"] = f"{'TTM yoy' if yoy is not None else label} {g1:.1%} (limited history)"
        note("revenue_growth_y1", "fewer than 3 fiscal years or no prior-year TTM: growth default uses a single measure")
    else:
        g1, prov["revenue_growth_y1"] = 0.05, "no history: 5% placeholder"
        note("revenue_growth_y1", "no usable revenue history; growth is a placeholder", "critical")
    commodity = cyc and f.sic is not None and any(lo <= f.sic <= hi for lo, hi in COMMODITY_SIC)
    ghi = COMMODITY_GROWTH_CAP if commodity else CYCLICAL_GROWTH_CAP if cyc else 0.30  # PLACEHOLDER cap for cyclicals: trailing revenue is usually near a peak
    g1c = _clamp(g1, -0.10, ghi)
    if g1c != g1:
        prov["revenue_growth_y1"] += f" (clamped to [-10%, {ghi:.0%}]" + ("; cyclical placeholder cap)" if cyc else ")")
    g1 = g1c

    # --- margins (lease-adjusted)
    def margin(p: PeriodData):
        m = _ratio(p.income.ebit, p.income.revenue)
        return None if m is None else m + lease_pct

    start = margin(ttm) if ttm else None
    start_note = ""
    med3 = statistics.median(m3) if len(m3 := [m for m in (margin(p) for p in last3) if m is not None]) == 3 else None
    if start is not None and med3 is not None and not cyc and start < med3 - MARGIN_DISTORTION:
        # a one-off charge (acquired IPR&D, impairment, restructuring) in the TTM window, not a lasting margin: use the 3-fiscal-year median
        note("ebit_margin_start", f"TTM EBIT margin {start:.1%} is {med3 - start:.0%} pts below the 3-fiscal-year median {med3:.1%}: treated as one-off charges; start margin = median", "warn")
        start_note = f" (TTM {start:.1%} is >{MARGIN_DISTORTION:.0%} pts below the 3-fiscal-year median: one-off charges assumed, median used)"
        start = med3
    hist = [m for m in [margin(p) for p in fy[-5:]] + [start] if m is not None]
    if start is None:
        start = statistics.median(hist) if hist else 0.10
        note("ebit_margin_start", "no TTM EBIT; using historical median or 10%")
    through = [m for m in (margin(p) for p in fy) if m is not None]
    if cyc and len(through) >= 4:  # through-cycle: median of all fiscal years, NOT tied to today's (peak or trough) margin
        # commodity producers: latest 3 FYs only; the all-years median is dominated by the 2021-22 price boom
        target = statistics.median(through[-COMMODITY_MARGIN_YEARS:] if commodity else through)
    else:
        target = _clamp(statistics.median(hist) if hist else start, start - 0.05, start + 0.05)
    raw_target, target = target, _clamp(target, -0.10, 0.60)
    prov["ebit_margin_start"] = (f"3-fiscal-year median EBIT margin {start:.1%}{start_note}" if start_note else f"TTM EBIT margin {start:.1%}") + (" (+ lease interest add-back)" if base.leases else "")
    prov["ebit_margin_target"] = (f"through-cycle: median of {min(len(through), COMMODITY_MARGIN_YEARS) if commodity else len(through)} fiscal-year margins (cyclical industry)" if cyc and len(through) >= 4
                                  else f"median of {len(hist)} margins, kept within +/-5 pt of start")
    if cyc and len(through) >= 4 and abs(start - target) > 0.10:
        note("ebit_margin_target", f"cyclical industry: current margin {start:.0%} is far from the through-cycle {target:.0%}; "
                                   "the default assumes a return to the average (reached over 5 years)", "info")
    if target != raw_target:
        prov["ebit_margin_target"] += f" (clamped from {raw_target:.1%} to [-10%, 60%])"
    converge = 5
    anchors = None
    if cyc and len(through) >= 4 and abs(start - target) > 0.10 and target >= LOSS_MAKER_TARGET:
        # three views of a cyclical: full mean reversion (bear), halfway (base), current margins largely persist (bull)
        thr = target
        target = (thr + start) / 2
        if start > thr:
            converge = CYCLICAL_PEAK_CONVERGE
        anchors = (min(start, thr), max(start, thr) - (0.05 if start > thr else 0.0))
        prov["ebit_margin_target"] = (f"MIDPOINT (assumption) of through-cycle median {thr:.1%} and current margin {start:.1%}; "
                                      f"bear = {anchors[0]:.0%}, bull = {anchors[1]:.0%}")
    if cyc and target < LOSS_MAKER_TARGET <= start:  # profitable now but a loss-heavy history (e.g. spin-off years): floor, don't call it a loss-maker
        note("ebit_margin_target", f"through-cycle median {target:.0%} is distorted by loss years; floored at {LOSS_MAKER_TARGET:.0%}. Set your own", "warn")
        prov["ebit_margin_target"] += f" (floored at {LOSS_MAKER_TARGET:.0%}: history contains loss years)"
        target = LOSS_MAKER_TARGET
        converge = CYCLICAL_PEAK_CONVERGE if start > target else converge
    if target < BREAKEVEN:  # a history-based target can't make a loss-maker profitable: use a visible placeholder
        prov["ebit_margin_target"] = (f"PLACEHOLDER {LOSS_MAKER_TARGET:.0%}: company is loss-making, so history gives no path to profit. "
                                      "This is your assumption, not data; set your own")
        note("ebit_margin_target", f"loss-making: target margin is a placeholder {LOSS_MAKER_TARGET:.0%} reached over 10 years; set your own", "warn")
        target, converge = LOSS_MAKER_TARGET, 10

    # --- tax
    taxes = pretaxes = 0.0
    n_tax = 0
    for p in last3:
        pretax = p.income.pretax_income if p.income.pretax_income is not None else (
            p.income.net_income + p.income.income_tax if None not in (p.income.net_income, p.income.income_tax) else None)
        if pretax and pretax > 0 and p.income.income_tax is not None:
            taxes, pretaxes, n_tax = taxes + p.income.income_tax, pretaxes + pretax, n_tax + 1
    if n_tax:  # pooled: a year with a tiny pretax income and a large tax charge cannot dominate, as it does in a mean of ratios
        raw_tax = taxes / pretaxes
        tax = _clamp(raw_tax, 0.10, 0.35)
        prov["tax_rate"] = f"pooled effective rate {raw_tax:.1%} (sum of taxes / sum of pretax income) over {n_tax} FY" + (" (clamped to 10-35%)" if tax != raw_tax else "")
    else:
        tax, prov["tax_rate"] = 0.21, "no profitable years: 21% statutory"
        note("tax_rate", "no positive pretax income in the last 3 FY; using 21%")

    # terminal growth: Damodaran (stable growth <= risk-free), capped at 3%, and at 2% for a shrinking business
    tg = min(rf - 0.0025, TERMINAL_GROWTH_CAP)
    prov["terminal_growth"] = "min(risk-free - 0.25%, 3%) (Damodaran: stable growth <= risk-free); ROIC-linked reinvestment pays for it"
    if cagr is not None and cagr < 0:
        tg = min(tg, TERMINAL_GROWTH_SHRINKING)
        prov["terminal_growth"] = f"min(risk-free - 0.25%, 2%): 5y revenue CAGR is negative ({cagr:.1%}), so a lower perpetuity; ROIC-linked reinvestment pays for it"
    tg = _clamp(tg, *LIMITS["terminal_growth"])

    # --- D&A, capex, SBC
    da = _mean([_ratio(p.income.da, p.income.revenue) for p in last3])
    da_basis = "3y mean"
    da_ttm = _ratio(ttm.income.da, ttm.income.revenue) if ttm else None
    if da is not None and da_ttm is not None and da_ttm < da:  # D&A lines mix bases across years (acquired-intangible amortisation rolling off): never above today's
        da, da_basis = da_ttm, "TTM (below the 3y mean)"
    cx = _mean([_ratio(p.cashflow.capex, p.income.revenue) for p in last3])
    if da is None:
        da = 0.03
        note("da", "D&A missing; using 3% of revenue", "warn")
    if cx is None:
        cx = da
        note("capex", "capex missing; using D&A", "warn")
    sbc = _mean([_ratio(p.income.sbc, p.income.revenue) for p in last3])
    if sbc is None:
        sbc = 0.0
        note("sbc", "SBC missing; set to 0", "info")
    prov["da_pct_rev_start"] = prov["da_pct_rev_end"] = f"min(3y mean, TTM) D&A / revenue = {da:.1%} ({da_basis})"
    prov["capex_pct_rev_start"] = prov["capex_pct_rev_end"] = f"3y mean capex / revenue = {cx:.1%}"
    prov["sbc_pct_rev"] = f"3y mean SBC / revenue = {sbc:.1%}"
    cx_end = cx
    if is_utility(f.sic):
        # rate-base build-out: capex >> D&A today can't be perpetual (a perpetuity of it gives negative FCFF); fade to D&A x (1+g)
        cx_end = da * (1 + tg)
        cx = max(cx, da)  # also floors tag-gap capex (AEP) at D&A
        prov["capex_pct_rev_start"] = f"utility: max(3y mean capex, D&A) / revenue = {cx:.1%}"
        prov["capex_pct_rev_end"] = f"utility: D&A x (1 + terminal growth) = {cx_end:.1%}"
        note("capex", "regulated utility: capex fades from the current build-out to D&A x (1+g) over the horizon", "info")
    elif cx > da * 1.15 and g1 > 0.025:
        # growth capex scales with growth: net investment (capex - D&A) shrinks in proportion as growth fades to the terminal rate
        cx_end = da + (cx - da) * _clamp(tg / g1, 0.0, 1.0)
        prov["capex_pct_rev_end"] = f"D&A + net capex x (terminal g / year-1 g) = {cx_end:.1%} (3y mean capex {cx:.1%})"
        note("capex", f"capex {cx:.1%} of revenue is above D&A {da:.1%}; net investment fades with growth to {cx_end:.1%} by the terminal year", "info")

    # --- NWC = (current assets ex cash - current liabilities ex current debt). Only current cash items: long-term securities
    # are cash-like in the bridge (cash_and_investments) but are not part of current assets.
    nwcs = []
    for p in fy[-5:]:
        b = p.balance
        if None not in (b.current_assets, b.current_liabilities):
            cash_cur = (b.cash or 0) + (b.short_term_investments or 0)
            nwcs.append((p.income.revenue, b.current_assets - cash_cur - (b.current_liabilities - (b.debt_current or 0))))
    ratios = [(n1 - n0) / (r1 - r0) for (r0, n0), (r1, n1) in zip(nwcs, nwcs[1:]) if r1 != r0][-4:]
    if ratios:
        nwc = _clamp(statistics.median(ratios), -0.20, 0.40)
        prov["nwc_pct_delta_rev"] = f"median change in net working capital / change in revenue over {len(ratios)} FY"
    else:
        nwc, prov["nwc_pct_delta_rev"] = 0.05, "working-capital items missing: 5%"
        note("nwc", "working-capital tags missing; using 5% of revenue change")

    # --- discount rate
    mcap = (base.price or 0) * base.diluted_shares
    dw = _clamp((base.debt + base.leases) / (base.debt + base.leases + mcap), 0, 0.60) if mcap else 0.0
    reg = macro.beta_adjusted
    # Hamada: unlevered x (1 + (1-t) D/E), market D/E incl. leases, same D/E as debt_weight
    relevered = None if macro.industry_beta is None else macro.industry_beta * (1 + (1 - tax) * dw / (1 - dw))
    ind_src = f"damodaran:industry_beta:{macro.damodaran_asof}"
    if reg is not None and relevered is not None:
        beta = BETA_REGRESSION_WEIGHT * reg + (1 - BETA_REGRESSION_WEIGHT) * relevered
        prov["beta"] = (f"{BETA_REGRESSION_WEIGHT:.2f} x Blume-adjusted 5y weekly regression vs SPY ({reg:.2f}) + {1 - BETA_REGRESSION_WEIGHT:.2f} x "
                        f"{ind_src} (unlevered, relevered at market D/E: {relevered:.2f})")
    elif reg is not None:
        beta, prov["beta"] = reg, "Blume-adjusted 5y weekly regression vs SPY"
    elif relevered is not None:
        beta, prov["beta"] = relevered, f"{ind_src} (unlevered, relevered at market D/E)"
    else:
        beta, prov["beta"] = 1.0, "1.0 fallback"
        note("beta", "no regression or industry beta; using 1.0")
    beta = _clamp(beta, *LIMITS["beta"])
    # terminal-stage beta reversion (stable growth => beta -> market, from either side): moves only the terminal discount rate
    twd = _clamp(-(beta - TERMINAL_BETA) * macro.erp * (1 - dw), -0.05, 0.05)
    if twd:
        prov["terminal_wacc_delta"] = f"PLACEHOLDER: terminal beta reverts {beta:.2f} -> {TERMINAL_BETA:.2f}, terminal WACC {twd:+.1%} vs forecast WACC"
    prov["debt_weight"] = "(debt + leases) / (debt + leases + market cap), capped at 60%"
    prov["risk_free"] = "FRED 10y Treasury"
    prov["equity_risk_premium"] = (f"damodaran:erp:{macro.damodaran_asof} (implied ERP)" if macro.damodaran_asof else "Damodaran implied ERP") if macro.erp != 0.045 else "default 4.5% (no Damodaran file)"

    em = _clamp(macro.industry_ev_ebitda if macro.industry_ev_ebitda else 12.0, 6.0, 25.0)
    prov["exit_ebitda_multiple"] = f"damodaran:ev_ebitda:{macro.damodaran_asof} (industry)" if macro.industry_ev_ebitda else "default 12x (no industry data)"

    # terminal ROIC (Damodaran): growth in perpetuity must be paid for; excess returns fade toward WACC (competition)
    wacc_est = (1 - dw) * (rf + beta * macro.erp) + dw * kd * (1 - tax)
    hist_roic = [y.roic for y in roic_tree(f).years[-3:] if y.roic is not None]
    if len(hist_roic) >= 3:
        med = statistics.median(hist_roic)
        premium = _clamp(TERMINAL_ROIC_PREMIUM_SHARE * (med - wacc_est), 0.0, TERMINAL_ROIC_SPREAD)
        why = f"3y median ROIC {med:.0%} vs WACC {wacc_est:.1%}: premium {premium:.1%} (half the excess, at most {TERMINAL_ROIC_SPREAD:.0%})"
    else:
        premium, why = 0.0, "fewer than 3 years of ROIC history: no premium"
    roic_t = wacc_est + premium
    prov["terminal_roic"] = f"PLACEHOLDER: WACC {wacc_est:.1%} + premium for durable excess returns; {why}; terminal reinvestment = g / ROIC x NOPAT"

    def lim(name, x):
        lo, hi = LIMITS[name]
        return _clamp(x, lo, hi)

    kw = dict(
        horizon_years=10, revenue_growth_y1=lim("revenue_growth_y1", g1), revenue_growth_end=None,
        ebit_margin_start=lim("ebit_margin_start", start), ebit_margin_target=lim("ebit_margin_target", target), margin_converge_years=converge,
        tax_rate=tax, da_pct_rev_start=lim("da_pct_rev_start", da), da_pct_rev_end=lim("da_pct_rev_end", da),
        capex_pct_rev_start=lim("capex_pct_rev_start", cx), capex_pct_rev_end=lim("capex_pct_rev_end", cx_end),
        nwc_pct_delta_rev=nwc, sbc_pct_rev=lim("sbc_pct_rev", sbc), risk_free=lim("risk_free", rf), beta=beta,
        equity_risk_premium=lim("equity_risk_premium", macro.erp), cost_of_debt_pretax=lim("cost_of_debt_pretax", kd), debt_weight=dw,
        terminal_growth=tg, exit_ebitda_multiple=em, terminal_wacc_delta=twd, terminal_roic=roic_t)
    # fix g up BEFORE validating: the Assumptions validator rejects a spread under 0.5 pt, so checking afterwards never ran
    w = Assumptions.model_construct(**kw).wacc
    if w + twd - tg < MIN_SPREAD:  # keep the default valid
        kw["terminal_growth"] = w + twd - MIN_SPREAD - 1e-9
        note("terminal_growth", "terminal growth lowered to stay 0.5 pt below WACC")
    a = Assumptions(**kw)
    if a.wacc < 0.06:
        note("wacc", f"computed WACC {a.wacc:.1%} is low; consider a higher discount rate", "warn")
    return Assumptions.model_validate(a.model_dump()), prov, dq, anchors


def scenarios(base: Assumptions, margins: tuple[float, float] | None = None) -> ScenarioSet:
    """Bear/bull as operating deltas on base (spec 1.2): revenue growth, margin and the exit multiple. The discount rate and
    terminal growth are the same in all three: WACC is determined by the market, not by the scenario."""
    def make(dg, dm, mult, m=None) -> Assumptions:
        lo, hi = LIMITS["revenue_growth_y1"]
        return base.model_copy(update={
            "revenue_growth_y1": _clamp(base.revenue_growth_y1 + dg, lo, hi),
            "ebit_margin_target": _clamp(base.ebit_margin_target + dm if m is None else m, *LIMITS["ebit_margin_target"]),
            "exit_ebitda_multiple": _clamp(base.exit_ebitda_multiple * mult, *LIMITS["exit_ebitda_multiple"])})

    bear = make(-0.03, -0.02, 0.8, margins[0] if margins else None)
    bull = make(+0.03, +0.02, 1.2, margins[1] if margins else None)  # margins: absolute cyclical anchors override the +/-2pt delta
    # revalidate (model_copy skips validators)
    return ScenarioSet(bear=Assumptions.model_validate(bear.model_dump()), base=base, bull=Assumptions.model_validate(bull.model_dump()))
