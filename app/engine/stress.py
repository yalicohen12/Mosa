"""Macro stress templates (#108): "what if this goes like 2008?" as AssumptionPatches.

Each template is data: the market shocks of a real episode (with their sources) plus a rule for the company's own
operating shock, taken from its own reported history for that episode when Mosa has it. The builder turns a template
into an AssumptionPatch, so a stressed valuation goes through exactly the same path as any other edit (apply_patch ->
value / montecarlo.run), never through a separate stress model.

Market numbers (decimals, percentage points as fractions):
- ERP: Damodaran's implied equity risk premium at year end (histimpl.xls; the same series as erp_history.csv).
- Credit spread: FRED BAA10Y (Moody's Baa corporate yield minus the 10-year Treasury), daily close on the date shown.
- Risk-free: FRED DGS10, daily close on the date shown.
Falls in the 10-year yield during a crisis (2008, 2020) are not applied: they were flight-to-safety moves while corporate
borrowing costs rose, and a lower discount rate would make a stress scenario raise value.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from app.engine.patch import AssumptionPatch, PatchOp, growth_schedule
from app.engine.schemas import Assumptions

StressId = Literal["gfc_2008", "rates_2022", "covid_2020"]


@dataclass(frozen=True)
class OperatingShock:
    """Company shock from its own history: revenue change base_year -> shock_year, and the margin fall from base_year to the
    lowest margin in trough_years. `generic_*` is used when that history is missing (approximate, and flagged as such)."""
    base_year: int
    shock_year: int
    margin_base_year: int  # pre-shock margin year (falls back to base_year when missing)
    trough_years: tuple[int, ...]
    recovery_years: tuple[int, ...]  # own growth in these years follows the shock year (the episode's recovery), when reported
    generic_revenue_change: float
    generic_margin_change: float
    generic_note: str


@dataclass(frozen=True)
class Template:
    id: StressId
    label: str
    description: str
    erp_change: float
    spread_change: float
    risk_free_change: float
    operating: OperatingShock | None
    sources: tuple[str, ...]


TEMPLATES: dict[StressId, Template] = {
    "gfc_2008": Template(
        id="gfc_2008", label="2008 financial crisis",
        description="Your company's own FY2008->FY2009 revenue change and peak-to-trough margin, with 2008's jump in the equity "
                    "risk premium and corporate credit spreads.",
        erp_change=0.0643 - 0.0437, spread_change=(5.82 - 2.52) / 100, risk_free_change=0.0,
        operating=OperatingShock(base_year=2008, shock_year=2009, margin_base_year=2007, trough_years=(2008, 2009), recovery_years=(2010, 2011), generic_revenue_change=-0.10,
                                 generic_margin_change=-0.03,
                                 generic_note="no FY2007-FY2009 history: generic shock of -10% revenue and -3 pt margin "
                                              "(approximately the S&P 500 aggregate in 2009)"),
        sources=("Damodaran implied ERP: 4.37% at end-2007 -> 6.43% at end-2008",
                 "FRED BAA10Y: 2.52% on 2007-12-31 -> 5.82% on 2008-12-31",
                 "FRED DGS10 fell 4.04% -> 2.25% (flight to safety; not applied)")),
    "rates_2022": Template(
        id="rates_2022", label="2022 rate shock",
        description="The 2022 repricing: the 10-year Treasury up 2.4 pt, a higher equity risk premium and slightly wider "
                    "spreads. No operating shock.",
        erp_change=0.0594 - 0.0424, spread_change=(1.99 - 1.85) / 100, risk_free_change=(3.88 - 1.52) / 100,
        operating=None,
        sources=("FRED DGS10: 1.52% on 2021-12-31 -> 3.88% on 2022-12-30",
                 "Damodaran implied ERP: 4.24% at end-2021 -> 5.94% at end-2022",
                 "FRED BAA10Y: 1.85% on 2021-12-30 -> 1.99% on 2022-12-30")),
    "covid_2020": Template(
        id="covid_2020", label="2020 pandemic",
        description="Your company's own FY2019->FY2020 revenue and margin change, with the March 2020 widening in credit spreads.",
        erp_change=0.0, spread_change=(3.93 - 1.98) / 100, risk_free_change=0.0,
        operating=OperatingShock(base_year=2019, shock_year=2020, margin_base_year=2019, trough_years=(2020,), recovery_years=(2021,), generic_revenue_change=-0.05,
                                 generic_margin_change=-0.02,
                                 generic_note="no FY2019-FY2020 history: generic shock of -5% revenue and -2 pt margin (approximate)"),
        sources=("FRED BAA10Y: 1.98% on 2019-12-31 -> 3.93% on 2020-03-31",
                 "Damodaran implied ERP fell from 5.20% (end-2019) to 4.72% (end-2020); no lasting ERP shock applied",
                 "FRED DGS10 fell 1.92% -> 0.70% (flight to safety; not applied)")),
}

# fiscal year -> (revenue, ebit); either may be None
History = dict[int, tuple[float | None, float | None]]


class StressPlan(BaseModel):
    template: StressId
    label: str
    description: str
    basis: Literal["own_history", "generic", "market_only"]
    revenue_change: float | None    # shock applied to year-1 growth (None = no revenue shock)
    recovery_path: list[float]      # own growth applied to the years after the shock (the episode's recovery)
    margin_change: float | None     # shock applied to the starting EBIT margin
    notes: list[str]
    sources: list[str]
    patch: AssumptionPatch


def _margin(h: History, y: int) -> float | None:
    rev, ebit = h.get(y, (None, None))
    return None if not rev or ebit is None or rev <= 0 else ebit / rev


def _own_shock(op: OperatingShock, h: History) -> tuple[float, float] | None:
    r0, r1 = h.get(op.base_year, (None, None))[0], h.get(op.shock_year, (None, None))[0]
    m0 = _margin(h, op.margin_base_year)
    if m0 is None:
        m0 = _margin(h, op.base_year)
    troughs = [m for y in op.trough_years if (m := _margin(h, y)) is not None]
    if not r0 or r1 is None or r0 <= 0 or m0 is None or not troughs:
        return None
    return r1 / r0 - 1, min(troughs) - m0


def _recovery(op: OperatingShock, h: History) -> list[float]:
    """Own revenue growth in the recovery years, stopping at the first year that is not reported."""
    out, prev = [], h.get(op.shock_year, (None, None))[0]
    for y in op.recovery_years:
        cur = h.get(y, (None, None))[0]
        if not prev or cur is None or prev <= 0:
            break
        out.append(cur / prev - 1)
        prev = cur
    return out


def build(template: StressId, a: Assumptions, history: History) -> StressPlan:
    """Turn a template into an AssumptionPatch for these assumptions. Shocks only ever make things worse: a company that
    grew through the episode gets no revenue shock, and a shock milder than the current assumptions is not applied."""
    t = TEMPLATES[template]
    ops: list[PatchOp] = []
    notes: list[str] = []
    basis: Literal["own_history", "generic", "market_only"] = "market_only"
    rev_chg = mar_chg = None
    recovery: list[float] = []
    if t.operating is not None:
        own = _own_shock(t.operating, history)
        if own is not None:
            basis = "own_history"
            rev_chg, mar_chg = own
            notes.append(f"own history: revenue FY{t.operating.base_year}->FY{t.operating.shock_year} {rev_chg:+.1%}, "
                         f"margin {mar_chg * 100:+.1f} pt")
        else:
            basis = "generic"
            rev_chg, mar_chg = t.operating.generic_revenue_change, t.operating.generic_margin_change
            notes.append(t.operating.generic_note)
        y1 = growth_schedule(a)[0]
        if rev_chg < 0 and rev_chg < y1:
            ops.append(PatchOp(field="growth_path", op="path_set", value=rev_chg, years=[1]))
            # replay the episode, not just its worst year: the company's own recovery growth follows, then the base path
            raw = _recovery(t.operating, history) if basis == "own_history" else []
            # never climb above the unstressed path: an acquisition (KO bought its bottler in 2010) or a catch-up beyond
            # the base forecast is not part of the stress
            sched, level, base_level, capped = growth_schedule(a), 1 + rev_chg, 1 + y1, False
            for i, g in enumerate(raw[: a.horizon_years - 1], start=2):
                base_level *= 1 + sched[i - 1]
                ceiling = base_level / level - 1
                if g > ceiling:
                    g, capped = ceiling, True
                level *= 1 + g
                recovery.append(g)
                ops.append(PatchOp(field="growth_path", op="path_set", value=g, years=[i]))
            if recovery:
                notes.append("then own recovery: " + ", ".join(f"FY{y} {g:+.1%}" for y, g in zip(t.operating.recovery_years, raw)))
            if capped:
                notes.append("recovery capped where it would rise above the unstressed forecast (acquisitions are not replayed)")
        else:
            notes.append("no revenue shock: the company's revenue held up in this episode, or year-1 growth is already lower")
            rev_chg = None
        if mar_chg < 0:
            ops.append(PatchOp(field="ebit_margin_start", op="add", value=mar_chg))
        else:
            notes.append("no margin shock: the margin did not fall in this episode")
            mar_chg = None
    if a.wacc_override is not None:
        # an explicit WACC ignores its inputs: move it by the equivalent change instead
        dw, tax = a.debt_weight, a.tax_rate
        dwacc = (1 - dw) * (t.risk_free_change + a.beta * t.erp_change) + dw * (t.risk_free_change + t.spread_change) * (1 - tax)
        if dwacc:
            ops.append(PatchOp(field="wacc_override", op="add", value=dwacc))
            notes.append(f"WACC override moved by the equivalent {dwacc * 100:+.2f} pt")
    else:
        if t.risk_free_change:
            ops.append(PatchOp(field="risk_free", op="add", value=t.risk_free_change))
        if t.erp_change:
            ops.append(PatchOp(field="equity_risk_premium", op="add", value=t.erp_change))
        if t.spread_change:
            ops.append(PatchOp(field="cost_of_debt_pretax", op="add", value=t.spread_change))
    if not ops:  # AssumptionPatch needs at least one op; a no-op set keeps the plan well-formed
        ops.append(PatchOp(field="beta", op="add", value=0.0))
        notes.append("this episode changes nothing for these assumptions")
    patch = AssumptionPatch(label=t.label, source="stress", ops=ops, rationale=t.description)
    return StressPlan(template=t.id, label=t.label, description=t.description, basis=basis, revenue_change=rev_chg,
                      recovery_path=recovery, margin_change=mar_chg, notes=notes, sources=list(t.sources), patch=patch)


class StressResult(BaseModel):
    plan: StressPlan
    warnings: list[str]                 # clamps from applying the patch
    assumptions: Assumptions            # the stressed assumptions
    value: float                        # value per share under stress
    value_change_pct: float | None      # vs the unstressed value
    prob_above_price: float | None      # Monte Carlo P(value > price) under stress (montecarlo.run, centred on the stressed assumptions)
    p10: float
    p50: float
    p90: float


class StressReport(BaseModel):
    ticker: str
    price: float | None
    base_value: float
    base_prob_above_price: float | None
    n: int                              # Monte Carlo draws per scenario
    results: list[StressResult]


class StressRequest(BaseModel):
    assumptions: Assumptions
    templates: list[StressId] | None = None   # None = all
