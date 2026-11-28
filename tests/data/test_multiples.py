from datetime import date, timedelta

from app.data.models import (Bar, BalanceSheet, CashFlow, Fundamentals, IncomeStmt, Period, PeriodData, PriceHistory)
from app.data.multiples import historical_multiples


def qtr(i, shares=100):
    end = date(2023, 3, 31) + timedelta(days=91 * i)
    p = Period(start=end - timedelta(days=90), end=end, kind="Q", fiscal_year=end.year, fiscal_quarter=1, filed=end + timedelta(days=30),
               first_filed=end + timedelta(days=30))
    return PeriodData(period=p, income=IncomeStmt(revenue=100, net_income=10, ebit=15, da=5, diluted_shares=shares),
                      balance=BalanceSheet(cash=50, debt_current=0, debt_noncurrent=150, equity=500), cashflow=CashFlow(cfo=20, capex=5, fcf=15))


def fund(n=8, shares=lambda i: 100):
    return Fundamentals(ticker="T", cik=1, quarterly=[qtr(i, shares(i)) for i in range(n)], latest_filing=date(2025, 1, 1), as_of="2025-01-01T00:00:00")


def prices(split=None):
    bars = [Bar(date=date(2023, 1, 1) + timedelta(days=k), open=1, high=1, low=1, close=40,
                adj_close=1, volume=1) for k in range(900)]
    return PriceHistory(ticker="T", bars=bars, splits=[split] if split else [], last_price=40, last_date=bars[-1].date)


def test_multiples_values():
    pts = historical_multiples(fund(), prices())
    assert len(pts) == 5  # first TTM needs 4 quarters
    p = pts[0]
    assert p.market_cap == 40 * 100 and p.pe == 4000 / 40 and p.pb == 4000 / 500
    assert p.ev == 4000 + 150 - 50 and abs(p.ev_ebitda - 4100 / 80) < 1e-9  # TTM ebit 60 + da 20


def test_ev_fcf_uses_unlevered_cash_flow():
    # EV is a claim on the whole firm, so the denominator adds back after-tax interest (#156)
    from app.engine.inputs import ttm_metrics
    f = fund()
    for q in f.quarterly:
        q.income = q.income.model_copy(update={"interest_expense": 4, "pretax_income": 12, "income_tax": 3})  # 25% effective
    p = historical_multiples(f, prices())[0]
    assert abs(p.ev_fcff - 4100 / (60 + 16 * 0.75)) < 1e-9  # TTM fcf 60 + interest 16 x (1 - 25%)
    f.ttm = f.quarterly[-1].model_copy(update={"cashflow": CashFlow(fcf=60),
                                                "income": IncomeStmt(interest_expense=16, pretax_income=48, income_tax=12)})
    assert ttm_metrics(f)["ev_fcf"] == (60 + 16 * 0.75) / 1e6


def test_split_basis_and_no_lookahead():
    # 4:1 split on 2024-01-15; quarters filed before it report shares on the old basis (25) and are scaled to 100.
    split = (date(2024, 1, 15), 4.0)
    f = fund(shares=lambda i: 25 if qtr(i).period.filed < split[0] else 100)
    pts = historical_multiples(f, prices(split))
    assert all(abs(p.market_cap - 4000) < 1e-9 for p in pts)
    shorter = historical_multiples(Fundamentals(**{**f.model_dump(), "quarterly": f.quarterly[:6]}), prices(split))
    assert [p.model_dump() for p in shorter] == [p.model_dump() for p in pts[:len(shorter)]]  # later filings don't change earlier points


def test_nonpositive_denominator_is_none():
    f = fund()
    for q in f.quarterly:
        q.income.net_income = -5
    assert historical_multiples(f, prices())[0].pe is None
