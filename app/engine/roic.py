"""ROIC tree and implied sustainable growth (#118). Pure: annual periods in, ratios out.

Growth costs reinvestment. A company that reinvests a share RR of its operating profit (NOPAT) at a return ROIC can
grow operating profit at about g = RR x ROIC without outside capital. A DCF whose growth sits well above that is
assuming capital it does not show, or returns it has never earned. This module computes the inputs from the filings:

- NOPAT = EBIT x (1 - effective tax), tax clamped to [0, 35%] (the default rate when the year's tax is unusable).
- Invested capital, operating approach: total assets - cash and investments - equity-method stakes
  - (current liabilities - current debt) - operating-lease liability. Excluding the lease liability matches EBIT, which
  is already after lease cost; excluding stakes matches EBIT, which excludes their income. It falls back to the
  financing approach (equity + debt + minorities - cash and investments) when current liabilities are not reported.
- ROIC = NOPAT / average invested capital = NOPAT margin x capital turnover (the tree).
- Reinvestment = change in invested capital; reinvestment rate = reinvestment / NOPAT, summed over the last 3 years.
- ROIIC (return on incremental capital) = change in NOPAT / sum of reinvestment, over up to 5 years.
- Sustainable growth = 3-year reinvestment rate x latest ROIC.
"""
from __future__ import annotations

from pydantic import BaseModel

from app.engine.fundamentals import Fundamentals, PeriodData

TAX_DEFAULT = 0.21
TAX_MAX = 0.35
GAP_WARN = 0.03  # warn when forecast growth exceeds sustainable growth by more than 3 points (#118)


class RoicYear(BaseModel):
    fiscal_year: int
    revenue: float | None
    ebit: float | None
    tax_rate: float
    nopat: float | None
    invested_capital: float | None
    ic_method: str                     # "operating" | "financing" | "none"
    avg_invested_capital: float | None
    nopat_margin: float | None
    capital_turnover: float | None
    roic: float | None
    reinvestment: float | None         # change in invested capital over the year
    reinvestment_rate: float | None    # reinvestment / NOPAT


class RoicTree(BaseModel):
    ticker: str
    years: list[RoicYear]              # oldest first
    latest_year: int | None
    roic: float | None
    nopat_margin: float | None
    ebit_margin: float | None
    tax_rate: float | None
    capital_turnover: float | None
    reinvestment_rate_3y: float | None
    roiic: float | None
    roiic_years: int | None            # span of the ROIIC window
    sustainable_growth: float | None   # reinvestment_rate_3y x roic
    notes: list[str]


def _tax(p: PeriodData) -> float:
    i = p.income
    if i.income_tax is None or not i.pretax_income or i.pretax_income <= 0:
        return TAX_DEFAULT
    return min(max(i.income_tax / i.pretax_income, 0.0), TAX_MAX)


def invested_capital(p: PeriodData) -> tuple[float | None, str]:
    b = p.balance
    cash = b.cash_and_investments or 0.0
    if b.total_assets is not None and b.current_liabilities is not None:
        ic = (b.total_assets - cash - (b.equity_investments or 0.0) - (b.other_investments or 0.0)
              - (b.current_liabilities - (b.debt_current or 0.0))
              - (b.operating_leases or 0.0))
        return ic, "operating"
    if b.equity is not None:
        return b.equity + (b.total_debt or 0.0) + (b.nci or 0.0) - cash, "financing"
    return None, "none"


def _div(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None or b == 0 else a / b


def roic_tree(f: Fundamentals) -> RoicTree:
    notes: list[str] = []
    annual = f.annual[-7:]
    years: list[RoicYear] = []
    prev_ic: float | None = None
    for p in annual:
        i = p.income
        t = _tax(p)
        nopat = None if i.ebit is None else i.ebit * (1 - t)
        ic, method = invested_capital(p)
        avg = None if ic is None else (ic if prev_ic is None else (ic + prev_ic) / 2)
        reinv = None if ic is None or prev_ic is None else ic - prev_ic
        roic = _div(nopat, avg) if avg is not None and avg > 0 else None
        years.append(RoicYear(fiscal_year=p.period.fiscal_year, revenue=i.revenue, ebit=i.ebit, tax_rate=t, nopat=nopat,
                              invested_capital=ic, ic_method=method, avg_invested_capital=avg,
                              nopat_margin=_div(nopat, i.revenue), capital_turnover=_div(i.revenue, avg) if avg and avg > 0 else None,
                              roic=roic, reinvestment=reinv, reinvestment_rate=_div(reinv, nopat) if nopat and nopat > 0 else None))
        prev_ic = ic
    years = years[1:] if len(years) > 1 else years  # the first year only seeds the average and the change in capital
    last = years[-1] if years else None
    if last and last.avg_invested_capital is not None and last.avg_invested_capital <= 0:
        notes.append("Invested capital is not positive (cash and investments exceed operating capital), so ROIC is not meaningful.")
    if any(y.ic_method == "financing" for y in years):
        notes.append("Current liabilities are not reported for some years, so invested capital uses equity + debt - cash there.")

    window = years[-3:]
    reinv3 = [y.reinvestment for y in window]
    nopat3 = [y.nopat for y in window]
    rr3 = None
    if window and None not in reinv3 and None not in nopat3:
        tot = sum(n for n in nopat3 if n is not None)
        rr3 = (sum(r for r in reinv3 if r is not None) / tot) if tot > 0 else None

    roiic, span = None, None
    w5 = years[-6:]
    if len(w5) >= 3 and w5[0].nopat is not None and w5[-1].nopat is not None:
        added = [y.reinvestment for y in w5[1:]]
        if None not in added:
            capital = sum(a for a in added if a is not None)
            if capital > 0:
                roiic, span = (w5[-1].nopat - w5[0].nopat) / capital, len(w5) - 1
            else:
                notes.append("Invested capital did not grow over the window, so the return on new capital is not defined.")

    roic = last.roic if last else None
    sustainable = rr3 * roic if rr3 is not None and roic is not None and roic > 0 else None
    if roic is not None and roic <= 0:
        notes.append("ROIC is not positive, so reinvestment does not fund growth at current returns; no sustainable-growth figure.")
    elif rr3 is None and window:
        notes.append("Operating profit over the last 3 years is not positive or capital is incomplete, so the reinvestment rate is not defined.")
    if rr3 is not None and rr3 > 1.5:
        notes.append("Reinvestment exceeded 150% of operating profit over 3 years: growth is being funded with outside capital.")
    if rr3 is not None and rr3 < 0:
        notes.append("Invested capital shrank over the last 3 years (negative reinvestment), so the implied sustainable growth is negative.")
    return RoicTree(ticker=f.ticker, years=years, latest_year=last.fiscal_year if last else None, roic=roic,
                    nopat_margin=last.nopat_margin if last else None,
                    ebit_margin=_div(last.ebit, last.revenue) if last else None, tax_rate=last.tax_rate if last else None,
                    capital_turnover=last.capital_turnover if last else None, reinvestment_rate_3y=rr3, roiic=roiic,
                    roiic_years=span, sustainable_growth=sustainable, notes=notes)


def growth_gap(sustainable: float | None, forecast_growth: float | None) -> tuple[float | None, bool]:
    """-> (forecast - sustainable, warn). Warn when the forecast exceeds sustainable growth by more than GAP_WARN."""
    if sustainable is None or forecast_growth is None:
        return None, False
    gap = forecast_growth - sustainable
    return gap, gap > GAP_WARN
