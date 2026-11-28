"""The engine's input contract: one company's reported fundamentals, as produced by the data layer.

Part of the Apache-2.0 engine (ADR 014): no imports from the rest of Mosa, so the engine can be reused on its own.
USD whole dollars, shares in units, rates as decimals, missing = None (never 0). app.data.models re-exports these."""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel


class Flag(BaseModel):
    code: str
    severity: Literal["info", "warn", "critical"] = "info"
    field: str | None = None
    message: str = ""
    period: date | None = None


class Period(BaseModel):
    start: date | None = None
    end: date
    kind: Literal["FY", "Q"]
    fiscal_year: int
    fiscal_quarter: int | None = None
    filed: date                 # latest filing date of any fact feeding this period
    first_filed: date | None = None  # earliest filing date (point-in-time multiples)
    shares_filed: date | None = None  # filing the diluted share count comes from (split basis)
    derived: bool = False


class IncomeStmt(BaseModel):
    revenue: float | None = None
    cogs: float | None = None
    gross_profit: float | None = None
    ebit: float | None = None
    da: float | None = None
    sbc: float | None = None
    interest_expense: float | None = None
    pretax_income: float | None = None
    income_tax: float | None = None
    net_income: float | None = None
    diluted_shares: float | None = None
    sga: float | None = None  # SellingGeneralAndAdministrativeExpense (quality scores)


class BalanceSheet(BaseModel):
    cash: float | None = None
    short_term_investments: float | None = None
    long_term_securities: float | None = None
    debt_current: float | None = None
    debt_noncurrent: float | None = None
    finance_leases: float | None = None
    operating_leases: float | None = None
    total_assets: float | None = None
    total_liabilities: float | None = None
    equity: float | None = None
    nci: float | None = None
    current_assets: float | None = None
    current_liabilities: float | None = None
    preferred: float | None = None             # PreferredStockValue (permanent equity); redeemable preferred sits in nci
    equity_investments: float | None = None    # EquityMethodInvestments (income excluded from EBIT, so valued at book)
    other_investments: float | None = None     # non-traded stakes + listed filers' separate debt securities, at carrying value
    pension_net_liability: float | None = None # noncurrent pension + retiree-medical liabilities - overfunded plan assets
    receivables: float | None = None           # quality scores (#105): Beneish DSRI
    ppe_net: float | None = None               # Beneish AQI / DEPI
    retained_earnings: float | None = None     # Altman RE / TA

    @property
    def total_debt(self) -> float | None:  # finance leases excluded (see spec 3.5)
        if self.debt_current is None and self.debt_noncurrent is None:
            return None
        return (self.debt_current or 0.0) + (self.debt_noncurrent or 0.0)

    @property
    def cash_and_investments(self) -> float | None:
        if self.cash is None and self.short_term_investments is None:
            return None
        return (self.cash or 0.0) + (self.short_term_investments or 0.0) + (self.long_term_securities or 0.0)


class CashFlow(BaseModel):
    cfo: float | None = None
    capex: float | None = None   # POSITIVE = outflow
    fcf: float | None = None


class FactSource(BaseModel):
    """Where one statement value came from (#107): the XBRL fact of the filing that reported it."""
    tag: str                    # us-gaap concept, e.g. "Revenues"
    accn: str = ""              # EDGAR accession number, e.g. "0000320193-26-000105"
    form: str = ""              # 10-K / 10-Q / ...
    filed: date | None = None
    fallback: bool = False      # read from a later tag in the field's fallback list, not its preferred us-gaap concept (#107)
    derived: bool = False       # computed from several facts (Q4 = FY - 9M, TTM sum, debt = total - current, carried forward)
    note: str | None = None     # how it was derived, when it was


class PeriodData(BaseModel):
    period: Period
    income: IncomeStmt = IncomeStmt()
    balance: BalanceSheet = BalanceSheet()
    cashflow: CashFlow = CashFlow()
    sources: dict[str, FactSource] = {}  # statement field (revenue, cash, capex, ...) -> filing it came from

    @property
    def fcff(self) -> float | None:
        """Unlevered FCF for EV multiples: fcf (CFO - capex, after interest) + after-tax interest.
        Tax = effective rate clamped to [0, 35%]; 21% statutory when pretax income is not positive."""
        fcf, i = self.cashflow.fcf, self.income
        if fcf is None:
            return None
        if not i.interest_expense:
            return fcf
        t = min(max(i.income_tax / i.pretax_income, 0.0), 0.35) if i.income_tax is not None and i.pretax_income and i.pretax_income > 0 else 0.21
        return fcf + abs(i.interest_expense) * (1 - t)


class Quality(BaseModel):
    flags: list[Flag] = []
    tags_used: dict[str, str] = {}


class FinPeriod(BaseModel):
    """One period of the residual-income inputs (financials only). All values in USD (not $M), shares in units. Null = not reported. See docs/specs/phase-5-contract.md."""
    label: str  # "FY2024" | "TTM"
    fiscal_year: int | None = None
    equity_common: float | None = None  # StockholdersEquity - preferred - NCI
    tangible_equity: float | None = None  # equity_common - goodwill - intangibles
    net_income_common: float | None = None
    diluted_shares: float | None = None
    buybacks: float | None = None  # positive = cash spent
    dividends_common: float | None = None  # positive = cash paid
    nii: float | None = None  # optional diagnostics, never valuation inputs
    provision: float | None = None
    deposits: float | None = None
    loans: float | None = None


class Financials(BaseModel):
    annual: list[FinPeriod] = []
    ttm: FinPeriod | None = None


class AnnualFigure(BaseModel):
    """Revenue and EBIT for one fiscal year, kept for every reported year (annual is capped at the last 10): stress tests
    need FY2007-FY2009."""
    fiscal_year: int
    revenue: float | None = None
    ebit: float | None = None


class Fundamentals(BaseModel):
    ticker: str
    cik: int
    name: str = ""
    fiscal_year_end_month: int | None = None
    currency: Literal["USD"] = "USD"
    sector: str | None = None
    industry: str | None = None
    sic: int | None = None
    sector_model: Literal["fcff", "residual_income", "unsupported"] = "fcff"
    annual: list[PeriodData] = []
    quarterly: list[PeriodData] = []
    ttm: PeriodData | None = None
    financials: Financials | None = None  # only when sector_model == "residual_income"
    shares_outstanding: float | None = None
    shares_outstanding_date: date | None = None
    long_history: list[AnnualFigure] = []  # every fiscal year with filings, oldest first (revenue, EBIT only)
    antidilutive_excluded: float | None = None  # latest FY: securities excluded from diluted EPS as anti-dilutive (shares)
    latest_filing: date
    quality: Quality = Quality()
    as_of: datetime


def build_ttm(quarterly: list[PeriodData]) -> PeriodData | None:
    q = quarterly[-4:]
    if len(q) < 4 or any(not 75 <= (b.period.end - a.period.end).days <= 105 for a, b in zip(q, q[1:])):
        return None
    add = lambda objs, f: None if any(getattr(o, f) is None for o in objs) else sum(getattr(o, f) for o in objs)  # noqa: E731
    inc = [p.income for p in q]
    cf = [p.cashflow for p in q]
    income = IncomeStmt(**{f: add(inc, f) for f in IncomeStmt.model_fields if f != "diluted_shares"})
    shares = [i.diluted_shares for i in inc]
    income.diluted_shares = sum(shares) / 4 if all(s is not None for s in shares) else None
    cash = CashFlow(cfo=add(cf, "cfo"), capex=add(cf, "capex"), fcf=add(cf, "fcf"))
    last = q[-1].period
    bal_fields = set(BalanceSheet.model_fields)
    sources = {k: (v if k in bal_fields else v.model_copy(update={"derived": True, "note": "sum of the last four quarters"}))
               for k, v in q[-1].sources.items()}
    return PeriodData(period=Period(start=q[0].period.start, end=last.end, kind="Q", fiscal_year=last.fiscal_year,
                                    fiscal_quarter=last.fiscal_quarter, filed=last.filed, first_filed=last.first_filed, derived=True),
                      income=income, balance=q[-1].balance, cashflow=cash, sources=sources)
