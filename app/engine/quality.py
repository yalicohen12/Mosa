"""Earnings and balance-sheet quality scores (#105): Altman Z / Z'', Beneish M, Piotroski F, plus accrual checks.

A margin of safety on a distressed or manipulated balance sheet is illusory. These are the standard, auditable scores,
computed from the same normalised XBRL annual periods the valuation uses. Every component is exposed with its formula
and inputs. A missing input never becomes a silent zero: Altman needs every term (else no score); Beneish replaces a
missing index with its neutral value (1, or 0 for TATA) and says so; Piotroski scores the signals it can compute out of
how many it could. Formulas and sources: docs/models/quality.md.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.engine.fundamentals import Fundamentals, PeriodData

Zone = Literal["safe", "grey", "distress", "unlikely_manipulator", "likely_manipulator", "strong", "neutral", "weak"]


class Component(BaseModel):
    key: str
    label: str
    formula: str
    value: float | None            # the ratio / index / signal (1, 0) itself
    coefficient: float | None = None
    contribution: float | None = None  # coefficient x value (what it adds to the score)
    imputed: bool = False          # Beneish only: missing index replaced by its neutral value
    missing: list[str] = []        # inputs that were not reported


class Score(BaseModel):
    name: str
    variant: str
    score: float | None
    out_of: int | None = None      # Piotroski: signals computed (score is out of this)
    zone: Zone | None
    zone_rule: str
    components: list[Component]
    missing: list[str]             # inputs missing anywhere in the score
    note: str
    source: str


class QualityReport(BaseModel):
    ticker: str
    fiscal_year: int | None
    prior_fiscal_year: int | None
    sic: int | None
    altman: Score
    beneish: Score
    piotroski: Score
    checks: list[Component]        # Sloan accruals, CFO / net income, SBC / FCF
    flags: list[str]


def _div(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None or b == 0 else a / b


def _need(names: dict[str, float | None]) -> list[str]:
    return [k for k, v in names.items() if v is None]


def is_manufacturer(sic: int | None) -> bool:
    """SIC 2000-3999 (Division D, manufacturing): the population Altman's original Z was fitted on."""
    return sic is not None and 2000 <= sic <= 3999


# ---------------- Altman
def altman(cur: PeriodData, market_cap: float | None, sic: int | None) -> Score:
    b, i = cur.balance, cur.income
    ta, tl = b.total_assets, b.total_liabilities
    wc = None if b.current_assets is None or b.current_liabilities is None else b.current_assets - b.current_liabilities
    mfg = is_manufacturer(sic)
    if mfg:
        terms = [("x1", "Working capital / total assets", "(current assets - current liabilities) / total assets", 1.2, wc, ta,
                  {"current_assets": b.current_assets, "current_liabilities": b.current_liabilities, "total_assets": ta}),
                 ("x2", "Retained earnings / total assets", "retained earnings / total assets", 1.4, b.retained_earnings, ta,
                  {"retained_earnings": b.retained_earnings, "total_assets": ta}),
                 ("x3", "EBIT / total assets", "EBIT / total assets", 3.3, i.ebit, ta, {"ebit": i.ebit, "total_assets": ta}),
                 ("x4", "Market value of equity / total liabilities", "market cap / total liabilities", 0.6, market_cap, tl,
                  {"market_cap": market_cap, "total_liabilities": tl}),
                 ("x5", "Sales / total assets", "revenue / total assets", 1.0, i.revenue, ta, {"revenue": i.revenue, "total_assets": ta})]
        variant, rule, cut = "Z (public manufacturers)", "Z > 2.99 safe; 1.81-2.99 grey; < 1.81 distress", (1.81, 2.99)
    else:
        terms = [("x1", "Working capital / total assets", "(current assets - current liabilities) / total assets", 6.56, wc, ta,
                  {"current_assets": b.current_assets, "current_liabilities": b.current_liabilities, "total_assets": ta}),
                 ("x2", "Retained earnings / total assets", "retained earnings / total assets", 3.26, b.retained_earnings, ta,
                  {"retained_earnings": b.retained_earnings, "total_assets": ta}),
                 ("x3", "EBIT / total assets", "EBIT / total assets", 6.72, i.ebit, ta, {"ebit": i.ebit, "total_assets": ta}),
                 ("x4", "Book equity / total liabilities", "shareholders' equity / total liabilities", 1.05, b.equity, tl,
                  {"equity": b.equity, "total_liabilities": tl})]
        variant, rule, cut = "Z'' (non-manufacturers)", "Z'' > 2.60 safe; 1.10-2.60 grey; < 1.10 distress", (1.10, 2.60)
    comps, missing = [], []
    for key, label, formula, coef, num, den, inputs in terms:
        v = _div(num, den)
        miss = _need(inputs)
        missing += miss
        comps.append(Component(key=key, label=label, formula=formula, value=v, coefficient=coef,
                               contribution=None if v is None else coef * v, missing=miss))
    score = None if any(c.contribution is None for c in comps) else sum(c.contribution or 0.0 for c in comps)
    zone: Zone | None = None if score is None else "distress" if score < cut[0] else "grey" if score < cut[1] else "safe"
    note = ("Original Z for SIC 2000-3999 manufacturers; Z'' (no sales term, book equity) for everyone else, since asset "
            "turnover varies too much across industries." + ("" if score is not None else " Not computed: an input is missing."))
    return Score(name="Altman", variant=variant, score=score, zone=zone, zone_rule=rule, components=comps, missing=sorted(set(missing)),
                 note=note, source="Altman (1968), J. Finance 23(4); Altman (2000) 'Predicting financial distress of companies', Z'' model")


# ---------------- Beneish
BENEISH = {"const": -4.84, "dsri": 0.920, "gmi": 0.528, "aqi": 0.404, "sgi": 0.892, "depi": 0.115, "sgai": -0.172,
           "tata": 4.679, "lvgi": -0.327}
BENEISH_CUTOFF = -1.78


def beneish(cur: PeriodData, prev: PeriodData) -> Score:
    c, p = cur, prev
    rev, rev0 = c.income.revenue, p.income.revenue

    def gm(x: PeriodData) -> float | None:
        r, cogs = x.income.revenue, x.income.cogs
        return None if r is None or cogs is None or r == 0 else (r - cogs) / r

    def aq(x: PeriodData) -> float | None:
        b = x.balance
        if b.current_assets is None or b.ppe_net is None or b.total_assets in (None, 0):
            return None
        return 1 - (b.current_assets + b.ppe_net + (b.long_term_securities or 0.0)) / (b.total_assets or 1.0)

    def dep(x: PeriodData) -> float | None:
        d, ppe = x.income.da, x.balance.ppe_net
        return None if d is None or ppe is None or d + ppe == 0 else d / (d + ppe)

    def lev(x: PeriodData) -> float | None:
        b = x.balance
        return None if b.current_liabilities is None or b.total_assets in (None, 0) else (
            (b.current_liabilities + (b.debt_noncurrent or 0.0)) / (b.total_assets or 1.0))

    gm0, gm1 = gm(p), gm(c)
    idx: list[tuple[str, str, str, float | None, dict[str, float | None]]] = [
        ("dsri", "Days sales in receivables index", "(receivables / sales) t / (receivables / sales) t-1",
         _div(_div(c.balance.receivables, rev), _div(p.balance.receivables, rev0)),
         {"receivables": c.balance.receivables, "receivables_prior": p.balance.receivables, "revenue": rev, "revenue_prior": rev0}),
        ("gmi", "Gross margin index", "gross margin t-1 / gross margin t", _div(gm0, gm1),
         {"cogs": c.income.cogs, "cogs_prior": p.income.cogs, "revenue": rev, "revenue_prior": rev0}),
        ("aqi", "Asset quality index", "[1 - (current assets + net PP&E + securities) / total assets] t / same t-1", _div(aq(c), aq(p)),
         {"current_assets": c.balance.current_assets, "ppe_net": c.balance.ppe_net, "ppe_net_prior": p.balance.ppe_net,
          "total_assets": c.balance.total_assets}),
        ("sgi", "Sales growth index", "sales t / sales t-1", _div(rev, rev0), {"revenue": rev, "revenue_prior": rev0}),
        ("depi", "Depreciation index", "[D&A / (D&A + net PP&E)] t-1 / same t", _div(dep(p), dep(c)),
         {"da": c.income.da, "da_prior": p.income.da, "ppe_net": c.balance.ppe_net, "ppe_net_prior": p.balance.ppe_net}),
        ("sgai", "SG&A index", "(SG&A / sales) t / (SG&A / sales) t-1", _div(_div(c.income.sga, rev), _div(p.income.sga, rev0)),
         {"sga": c.income.sga, "sga_prior": p.income.sga}),
        ("lvgi", "Leverage index", "[(current liabilities + long-term debt) / total assets] t / same t-1", _div(lev(c), lev(p)),
         {"current_liabilities": c.balance.current_liabilities, "total_assets": c.balance.total_assets}),
        ("tata", "Total accruals to total assets", "(net income - cash from operations) / total assets",
         None if c.income.net_income is None or c.cashflow.cfo is None else _div(c.income.net_income - c.cashflow.cfo, c.balance.total_assets),
         {"net_income": c.income.net_income, "cfo": c.cashflow.cfo, "total_assets": c.balance.total_assets}),
    ]
    comps, missing = [], []
    for key, label, formula, raw, inputs in idx:
        miss = _need(inputs)
        imputed = raw is None
        if imputed:
            missing += miss or [key]
        v = (0.0 if key == "tata" else 1.0) if raw is None else raw
        comps.append(Component(key=key, label=label, formula=formula, value=v, coefficient=BENEISH[key],
                               contribution=BENEISH[key] * v, imputed=imputed, missing=miss))
    score = BENEISH["const"] + sum(c.contribution or 0.0 for c in comps)
    n_imp = sum(c.imputed for c in comps)
    zone: Zone = "likely_manipulator" if score > BENEISH_CUTOFF else "unlikely_manipulator"
    note = ("Eight-variable model. Above -1.78 the profile resembles the earnings manipulators in Beneish's sample; it is a "
            "screen, not proof." + (f" {n_imp} of 8 indices not computable and set to their neutral value (1; TATA 0)." if n_imp else ""))
    return Score(name="Beneish", variant="M-score (8 variables)", score=score, zone=zone, zone_rule="M > -1.78 likely manipulator",
                 components=comps, missing=sorted(set(missing)), note=note,
                 source="Beneish (1999), 'The Detection of Earnings Manipulation', Financial Analysts Journal 55(5)")


# ---------------- Piotroski
def piotroski(cur: PeriodData, prev: PeriodData, prev2: PeriodData | None) -> Score:
    c, p = cur, prev
    ta_begin = p.balance.total_assets                      # beginning-of-year assets for year t
    ta_begin0 = prev2.balance.total_assets if prev2 else None  # ... for year t-1
    roa = _div(c.income.net_income, ta_begin)
    roa0 = _div(p.income.net_income, ta_begin0 if ta_begin0 is not None else p.balance.total_assets)
    cfo_ta = _div(c.cashflow.cfo, ta_begin)

    def lev(x: PeriodData, assets: float | None) -> float | None:
        return _div(x.balance.debt_noncurrent if x.balance.debt_noncurrent is not None else (0.0 if x.balance.total_debt is not None else None), assets)

    def cr(x: PeriodData) -> float | None:
        return _div(x.balance.current_assets, x.balance.current_liabilities)

    def gm(x: PeriodData) -> float | None:
        r, cogs = x.income.revenue, x.income.cogs
        return None if r is None or cogs is None or r == 0 else (r - cogs) / r

    def turn(x: PeriodData, assets: float | None) -> float | None:
        return _div(x.income.revenue, assets)

    def sig(cond: bool | None) -> float | None:
        return None if cond is None else float(cond)

    def gt(a: float | None, b: float | None) -> bool | None:
        return None if a is None or b is None else a > b

    sh, sh0 = c.income.diluted_shares, p.income.diluted_shares
    signals = [
        ("roa", "Positive return on assets", "net income / beginning total assets > 0", sig(None if roa is None else roa > 0), ["net_income", "total_assets_prior"]),
        ("cfo", "Positive cash from operations", "cash from operations > 0", sig(None if c.cashflow.cfo is None else c.cashflow.cfo > 0), ["cfo"]),
        ("droa", "Improving return on assets", "ROA t > ROA t-1", sig(gt(roa, roa0)), ["net_income_prior"]),
        ("accrual", "Cash earnings exceed accounting earnings", "CFO / assets > ROA", sig(gt(cfo_ta, roa)), ["cfo", "net_income"]),
        ("dlever", "Falling leverage", "long-term debt / assets t < t-1", sig(gt(lev(p, ta_begin0 or p.balance.total_assets), lev(c, ta_begin))), ["debt_noncurrent"]),
        ("dliquid", "Improving current ratio", "current ratio t > t-1", sig(gt(cr(c), cr(p))), ["current_assets", "current_liabilities"]),
        ("eq_offer", "No new shares issued", "diluted shares t <= t-1", sig(None if sh is None or sh0 is None else sh <= sh0 * 1.001), ["diluted_shares"]),
        ("dmargin", "Improving gross margin", "gross margin t > t-1", sig(gt(gm(c), gm(p))), ["cogs"]),
        ("dturn", "Improving asset turnover", "sales / beginning assets t > t-1", sig(gt(turn(c, ta_begin), turn(p, ta_begin0 or p.balance.total_assets))), ["revenue"]),
    ]
    comps = [Component(key=k, label=lab, formula=f, value=v, coefficient=1.0, contribution=v, missing=[] if v is not None else m)
             for k, lab, f, v, m in signals]
    done = [c.value for c in comps if c.value is not None]
    score = float(sum(done)) if done else None
    n = len(done)
    missing = sorted({m for c in comps for m in c.missing})
    zone: Zone | None = None
    if score is not None and n:
        on9 = score * 9 / n  # rescale to the 9-signal scale: 2 of 8 is weak (2.25), 7 of 8 is strong (7.9)
        zone = "strong" if on9 >= 7.5 else "weak" if on9 < 2.5 else "neutral"
    note = ("Nine binary signals of profitability, funding and efficiency; 8-9 strong, 0-2 weak (scaled when some signals "
            "cannot be computed)." + (f" Scored on {n} of 9 signals." if n < 9 else ""))
    return Score(name="Piotroski", variant="F-score", score=score, out_of=n, zone=zone, zone_rule="8-9 strong; 0-2 weak",
                 components=comps, missing=missing, note=note,
                 source="Piotroski (2000), 'Value Investing: The Use of Historical Financial Statement Information', J. Accounting Research 38")


# ---------------- accrual checks
def checks(cur: PeriodData, prev: PeriodData) -> list[Component]:
    c, p = cur, prev
    avg_ta = None if c.balance.total_assets is None or p.balance.total_assets is None else (c.balance.total_assets + p.balance.total_assets) / 2
    ni, cfo = c.income.net_income, c.cashflow.cfo
    fcf, sbc = c.cashflow.fcf, c.income.sbc
    return [
        Component(key="sloan", label="Sloan accruals ratio", formula="(net income - CFO) / average total assets; above about 10% is a warning",
                  value=None if ni is None or cfo is None else _div(ni - cfo, avg_ta), missing=_need({"net_income": ni, "cfo": cfo, "total_assets": avg_ta})),
        Component(key="cfo_ni", label="Cash conversion", formula="CFO / net income; persistently below 1 means earnings are not turning into cash",
                  value=_div(cfo, ni) if ni and ni > 0 else None, missing=_need({"net_income": ni, "cfo": cfo})),
        Component(key="sbc_fcf", label="Stock compensation / free cash flow", formula="SBC / (CFO - capex); the share of FCF paid in stock",
                  value=_div(sbc, fcf) if fcf and fcf > 0 else None, missing=_need({"sbc": sbc, "fcf": fcf})),
    ]


def report(f: Fundamentals, market_cap: float | None) -> QualityReport:
    """Scores for the latest fiscal year against the one before (Piotroski also uses the year before that)."""
    a = f.annual
    flags: list[str] = []
    if len(a) < 2:
        raise ValueError("quality scores need at least two fiscal years of filings")
    cur, prev = a[-1], a[-2]
    prev2 = a[-3] if len(a) >= 3 else None
    if prev2 is None:
        flags.append("only two fiscal years: Piotroski uses end-of-year assets for the prior year")
    if market_cap is None:
        flags.append("no market price: Altman's market-value term cannot be computed")
    return QualityReport(ticker=f.ticker, fiscal_year=cur.period.fiscal_year, prior_fiscal_year=prev.period.fiscal_year, sic=f.sic,
                         altman=altman(cur, market_cap, f.sic), beneish=beneish(cur, prev), piotroski=piotroski(cur, prev, prev2),
                         checks=checks(cur, prev), flags=flags)
