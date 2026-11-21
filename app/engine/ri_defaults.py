"""History-based defaults for the residual-income model (financials). Suggestions, not truth. See docs/models/residual-income.md."""
from __future__ import annotations

import statistics

from pydantic import BaseModel

from app.engine.errors import Unsupported
from app.engine.fundamentals import Financials, FinPeriod
from app.engine.defaults import MacroInputs, _clamp
from app.engine.residual_income import RI_LIMITS, RIAssumptions, RIBase, RI_MIN_SPREAD
from app.engine.schemas import LIMITS

TANGIBLE_THRESHOLD = 0.20  # goodwill + intangibles / equity above this: value on tangible book
ROE_CAP = 0.40  # placeholder guard; SCHW's real ROTCE is ~39% (a 25% cap understated it)
JUMP = 0.35  # year-on-year equity or share-count change that suggests an acquisition
FADE_WEIGHT = 0.5  # roe_end = blend of roe_start and Ke + 2pt (PLACEHOLDER weight, a judgement)
KE_PREMIUM = 0.02
LOSS_MAKER_ROE_END = 0.10  # PLACEHOLDER sustainable ROE for loss-makers
DEFAULT_PAYOUT = 0.50  # used only when no payout history exists
BEAR_DELTA, BULL_DELTA = (-0.02, +0.01), (+0.02, -0.005)  # (roe_end, Ke) shifts


def _latest(fin: Financials) -> FinPeriod | None:
    return fin.ttm if fin.ttm and fin.ttm.equity_common else (fin.annual[-1] if fin.annual else None)


def _use_tangible(p: FinPeriod | None) -> bool:
    return bool(p and p.equity_common and p.equity_common > 0 and p.tangible_equity is not None and p.tangible_equity > 0  # negative tangible book (BLK) is not a valuation base
                and (p.equity_common - p.tangible_equity) / p.equity_common > TANGIBLE_THRESHOLD)


def _eq(p: FinPeriod, tangible: bool):
    return p.tangible_equity if tangible else p.equity_common


def _roes(fin: Financials, tangible: bool) -> list[float]:
    """FY ROE = net income to common / average book (opening and closing; closing only for the first year), on the chosen basis."""
    out, prev = [], None
    for p in fin.annual:
        e = _eq(p, tangible)
        if p.net_income_common is not None and e and e > 0:
            avg = (e + prev) / 2 if prev and prev > 0 else e
            out.append(p.net_income_common / avg)
        prev = e
    return out


def _payouts(fin: Financials) -> list[float]:
    out = []
    for p in fin.annual:
        if p.net_income_common and p.net_income_common > 0 and (p.dividends_common is not None or p.buybacks is not None):
            out.append(((p.dividends_common or 0.0) + (p.buybacks or 0.0)) / p.net_income_common)
    return out


def ri_base_from_financials(fin: Financials, price: float | None, splits=(), shares_outstanding: float | None = None) -> RIBase:
    # ponytail: `splits` is accepted for signature parity with base_from_fundamentals but unused: FinPeriod carries no share-count basis date
    p = _latest(fin)
    if p is None or not p.equity_common:
        raise Unsupported("no common equity in SEC filings")
    sh = p.diluted_shares or next((x.diluted_shares for x in reversed(fin.annual) if x.diluted_shares), None)
    if not sh:
        raise Unsupported("no diluted share count in SEC filings")
    warn = []
    if shares_outstanding and 0.5 < shares_outstanding / sh < 2:  # current cover-page count beats the weighted-average diluted count (BAC: 6.90B vs 7.31B)
        sh = shares_outstanding
    elif shares_outstanding:
        warn.append("cover-page share count differs >2x from the filed diluted count; using the filed count")
    shm = sh / 1e6
    total = p.equity_common / 1e6 / shm
    tang = (p.tangible_equity if p.tangible_equity is not None else p.equity_common) / 1e6 / shm
    if p.tangible_equity is None:
        warn.append("tangible equity unavailable; tangible book set to total book")
    if p.equity_common <= 0:
        warn.append("common equity is not positive")
    return RIBase(book_value_ps=tang if _use_tangible(p) else total, tangible_bv_ps=tang, total_bv_ps=total, price=price,
                  diluted_shares=shm, warnings=tuple(warn))


def derive_ri_assumptions(fin: Financials, macro: MacroInputs, price: float | None, shares_m: float
                          ) -> tuple[RIAssumptions, dict[str, str], list[dict], tuple[float, float] | None]:
    """-> (base RIAssumptions, provenance per field, data-quality notes [{field,severity,msg}], (bear, bull) roe_end anchors or None)."""
    prov: dict[str, str] = {}
    dq: list[dict] = []
    note = lambda field, msg, sev="warn": dq.append({"field": field, "severity": sev, "msg": msg})  # noqa: E731
    rf = macro.risk_free
    cur = _latest(fin)
    tang = _use_tangible(cur)
    prov["use_tangible"] = (f"goodwill + intangibles > {TANGIBLE_THRESHOLD:.0%} of common equity: tangible book" if tang
                            else f"goodwill + intangibles <= {TANGIBLE_THRESHOLD:.0%} of common equity (or unknown): total common equity")

    # --- Ke = rf + beta * ERP (no debt, no WACC)
    beta = macro.beta_adjusted if macro.beta_adjusted is not None else macro.industry_beta
    if beta is None:
        beta = 1.0
        note("cost_of_equity", "no regression or industry beta; using 1.0")
    beta = _clamp(beta, *LIMITS["beta"])
    ke = _clamp(rf + beta * macro.erp, *RI_LIMITS["cost_of_equity"])
    prov["cost_of_equity"] = f"risk-free {rf:.2%} + beta {beta:.2f} x ERP {macro.erp:.2%}"
    prov["risk_free"] = "FRED 10y Treasury"
    tg = _clamp(min(0.025, rf - 0.0025), RI_LIMITS["terminal_growth"][0], min(rf, RI_LIMITS["terminal_growth"][1]))
    tg = min(tg, ke - RI_MIN_SPREAD)
    prov["terminal_growth"] = "min(2.5%, risk-free - 0.25%)"
    prov["persistence"] = "1.0: excess returns persist (set < 1 to let them decay)"

    # --- ROE path
    roes = _roes(fin, tang)
    last3 = roes[-3:]
    if len(last3) < 3:
        note("roe_start", f"only {len(last3)} fiscal years of ROE history", "warn")
    med = statistics.median(last3) if last3 else None
    ttm_roe = None
    if fin.ttm and fin.ttm.net_income_common is not None:
        e1, e0 = _eq(fin.ttm, tang), (_eq(fin.annual[-1], tang) if fin.annual else None)
        avg = (e1 + e0) / 2 if e1 and e0 and e1 > 0 and e0 > 0 else e1
        ttm_roe = fin.ttm.net_income_common / avg if avg and avg > 0 else None
    horizon = 10
    loss_maker = med is None or med <= 0.0
    if loss_maker:
        start = _clamp(ttm_roe if ttm_roe is not None else 0.0, RI_LIMITS["roe_start"][0], LOSS_MAKER_ROE_END)
        end = LOSS_MAKER_ROE_END
        prov["roe_start"] = f"TTM net income / average book = {start:.1%}" if ttm_roe is not None else "no ROE history: 0%"
        prov["roe_end"] = (f"PLACEHOLDER {LOSS_MAKER_ROE_END:.0%}: ROE history is not positive, so history gives no sustainable return. "
                           "This is your assumption, not data; set your own")
        note("roe_end", f"loss-making or no ROE history: sustainable ROE is a placeholder {LOSS_MAKER_ROE_END:.0%} reached over {horizon} years; set your own", "warn")
    else:
        start = _clamp(med, 0.0, ROE_CAP)
        end = _clamp(FADE_WEIGHT * start + (1 - FADE_WEIGHT) * (ke + KE_PREMIUM), 0.0, ROE_CAP)
        prov["roe_start"] = f"median of last {len(last3)} FY ROE on average {'tangible' if tang else 'common'} equity = {med:.1%}" + (" (clamped to 0-40%)" if start != med else "")
        prov["roe_end"] = f"{FADE_WEIGHT:.0%} x roe_start + {1 - FADE_WEIGHT:.0%} x (Ke + {KE_PREMIUM:.0%}) = {end:.1%} (blend weight is a judgement)"
        if end < ke:
            note("roe_end", f"sustainable ROE {end:.1%} is below Ke {ke:.1%}: the model values the franchise below book", "info")

    if ttm_roe is not None and not loss_maker and abs(ttm_roe - start) > 0.05:
        note("roe_start", f"TTM ROE {ttm_roe:.1%} differs from the 3-year median {start:.1%} by more than 5pt (one-offs or an acquisition?); check roe_start", "warn")
    last4 = fin.annual[-4:]
    for prev, p in zip(last4, last4[1:]):  # only transitions inside the 3-year ROE window
        for what, a_, b_ in (("equity", prev.equity_common, p.equity_common), ("share count", prev.diluted_shares, p.diluted_shares)):
            if a_ and b_ and a_ > 0 and abs(b_ / a_ - 1) > JUMP:
                note("roe_start", f"{what} moved {b_ / a_ - 1:+.0%} in {p.label}: acquisition or restructuring suspected, so ROE history around it is unreliable", "warn")

    # --- payout
    pays = _payouts(fin)[-3:]
    if pays:
        pm = statistics.median(pays)
        payout = _clamp(pm, 0.0, RI_LIMITS["payout"][1])
        prov["payout"] = f"median (dividends + buybacks) / net income over {len(pays)} FY = {pm:.0%}" + (" (clamped to 0-95%)" if payout != pm else "")
    else:
        payout = DEFAULT_PAYOUT
        prov["payout"] = f"no distribution history: {DEFAULT_PAYOUT:.0%} placeholder"
        note("payout", f"no payout history; using {DEFAULT_PAYOUT:.0%}", "warn")

    a = RIAssumptions(horizon_years=horizon, roe_start=_clamp(start, *RI_LIMITS["roe_start"]), roe_end=_clamp(end, *RI_LIMITS["roe_end"]),
                      payout=payout, cost_of_equity=ke, terminal_growth=tg, use_tangible=tang, persistence=1.0,
                      risk_free=_clamp(rf, *RI_LIMITS["risk_free"]))
    if cur is None or not cur.equity_common or cur.equity_common <= 0:
        note("use_tangible", "common equity missing or not positive: book value unusable", "critical")
    else:  # input sanity (critical = reliability 'low')
        if cur.tangible_equity is not None and cur.tangible_equity <= 0:
            note("tangible_equity", "tangible equity <= 0 (goodwill/intangibles exceed book): valued on total common equity, check it suits this business", "critical")
        if price and shares_m and cur.equity_common / 1e6 / shares_m < 0.01 * price:
            note("equity_common", "book value per share is under 1% of the price: tiny equity, RI value is not meaningful", "critical")
        ni = cur.net_income_common
        if ni is not None and abs(ni / cur.equity_common) > 1.0:
            note("net_income_common", f"net income / equity = {ni / cur.equity_common:.0%}: absurd for a balance-sheet business, inputs suspect", "critical")
    return a, prov, dq, None


def ri_scenarios(base: RIAssumptions, anchors: tuple[float, float] | None = None) -> dict[str, RIAssumptions]:
    """bear/base/bull: shift roe_end and Ke (anchors = absolute (bear, bull) roe_end override the roe_end shift); re-validated."""
    def make(d_roe, d_ke, roe_abs=None) -> RIAssumptions:
        ke = _clamp(base.cost_of_equity + d_ke, *RI_LIMITS["cost_of_equity"])
        tg = min(base.terminal_growth, base.risk_free, ke - RI_MIN_SPREAD)
        roe = _clamp(base.roe_end + d_roe if roe_abs is None else roe_abs, *RI_LIMITS["roe_end"])
        return RIAssumptions.model_validate(base.model_copy(update={"roe_end": roe, "cost_of_equity": ke, "terminal_growth": tg}).model_dump())

    return {"bear": make(*BEAR_DELTA, anchors[0] if anchors else None), "base": base, "bull": make(*BULL_DELTA, anchors[1] if anchors else None)}
