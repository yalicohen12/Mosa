"""ROIC tree (#118): hand-computed golden components, the sustainable-growth identity and honest edge cases."""
from datetime import date, datetime

import pytest

from app.engine.fundamentals import BalanceSheet, CashFlow, Fundamentals, IncomeStmt, Period, PeriodData
from app.engine.roic import growth_gap, invested_capital, roic_tree


def pd(year: int, *, rev: float, ebit: float, ta: float, cl: float = 100.0, cash: float = 50.0, tax: float = 25.0,
       pretax: float = 100.0, eq: float | None = None) -> PeriodData:
    e = date(year, 12, 31)
    return PeriodData(period=Period(start=date(year, 1, 1), end=e, kind="FY", fiscal_year=year, filed=e, first_filed=e),
                      income=IncomeStmt(revenue=rev, ebit=ebit, income_tax=tax, pretax_income=pretax),
                      balance=BalanceSheet(total_assets=ta, current_liabilities=cl, cash=cash, debt_current=10.0, equity=eq,
                                           operating_leases=20.0),
                      cashflow=CashFlow())


def fund(periods: list[PeriodData]) -> Fundamentals:
    return Fundamentals(ticker="T", cik=1, annual=periods, latest_filing=date(2026, 1, 1), as_of=datetime(2026, 1, 1))


def test_invested_capital_operating_approach():
    # 1000 assets - 50 cash - (100 current liabilities - 10 current debt) - 20 lease liability = 840
    assert invested_capital(pd(2024, rev=1, ebit=1, ta=1000.0)) == (840.0, "operating")


def test_tree_golden():
    # IC: 840, 940, 1040, 1140 (+100 a year). Tax 25%. NOPAT 150, 165, 180, 195.
    f = fund([pd(2023, rev=1000, ebit=200, ta=1000.0), pd(2024, rev=1100, ebit=220, ta=1100.0),
              pd(2025, rev=1200, ebit=240, ta=1200.0), pd(2026, rev=1300, ebit=260, ta=1300.0)])
    r = roic_tree(f)
    assert [y.fiscal_year for y in r.years] == [2024, 2025, 2026]  # the first year only seeds the average
    last = r.years[-1]
    assert last.nopat == pytest.approx(195.0) and last.avg_invested_capital == pytest.approx(1090.0)
    assert r.roic == pytest.approx(195 / 1090)
    assert r.roic == pytest.approx(r.nopat_margin * r.capital_turnover)       # the tree: margin x turnover
    assert r.nopat_margin == pytest.approx(0.15) and r.capital_turnover == pytest.approx(1300 / 1090)
    assert r.reinvestment_rate_3y == pytest.approx(300 / 540)                  # (100 x 3) / (165 + 180 + 195)
    assert r.roiic == pytest.approx((195 - 165) / 200) and r.roiic_years == 2
    assert r.sustainable_growth == pytest.approx(r.reinvestment_rate_3y * r.roic)


def test_growth_gap_warns_above_three_points():
    assert growth_gap(0.05, 0.07) == (pytest.approx(0.02), False)
    assert growth_gap(0.05, 0.09)[1] is True
    assert growth_gap(None, 0.09) == (None, False)


def test_negative_roic_gives_no_sustainable_growth():
    f = fund([pd(2023, rev=1000, ebit=-50, ta=1000.0), pd(2024, rev=900, ebit=-80, ta=1100.0)])
    r = roic_tree(f)
    assert r.roic is not None and r.roic < 0 and r.sustainable_growth is None
    assert any("not positive" in n for n in r.notes)


def test_non_positive_capital_is_not_a_roic():
    # cash larger than operating assets: invested capital negative, ROIC undefined rather than a huge or negative number
    f = fund([pd(2023, rev=1000, ebit=200, ta=300.0, cash=400.0), pd(2024, rev=1000, ebit=200, ta=300.0, cash=400.0)])
    r = roic_tree(f)
    assert r.roic is None and r.sustainable_growth is None
    assert any("Invested capital is not positive" in n for n in r.notes)


def test_financing_fallback_when_current_liabilities_missing():
    p = pd(2024, rev=1, ebit=1, ta=1000.0, eq=500.0)
    p.balance.current_liabilities = None
    p.balance.debt_noncurrent = 100.0
    ic, method = invested_capital(p)
    assert method == "financing" and ic == pytest.approx(500 + 110 - 50)
