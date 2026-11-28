"""Financial statements service (ADR 019): shapes normalised fundamentals into statement rows. No FastAPI, no SQL.

The data layer already normalises annual, quarterly (Q4 derived as FY - 9M when not reported) and TTM periods; this
service only selects, labels and attaches the data-quality flags that belong to a statement line, so the Financials tab
shows exactly the numbers the valuation uses.
"""
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

from app.data.models import Fundamentals, PeriodData

# (key, label, statement) in display order; values are USD (shares in units), never scaled here
LINES: list[tuple[str, str, str]] = [
    ("revenue", "Revenue", "income"), ("cogs", "Cost of revenue", "income"), ("gross_profit", "Gross profit", "income"),
    ("ebit", "Operating income (EBIT)", "income"), ("da", "Depreciation & amortization", "income"),
    ("sbc", "Stock-based compensation", "income"), ("interest_expense", "Interest expense", "income"),
    ("pretax_income", "Pretax income", "income"), ("income_tax", "Income tax", "income"),
    ("net_income", "Net income", "income"), ("diluted_shares", "Diluted shares", "income"),
    ("cash", "Cash & equivalents", "balance"), ("short_term_investments", "Short-term investments", "balance"),
    ("long_term_securities", "Long-term securities", "balance"), ("current_assets", "Current assets", "balance"),
    ("total_assets", "Total assets", "balance"), ("current_liabilities", "Current liabilities", "balance"),
    ("debt_current", "Debt, current", "balance"), ("debt_noncurrent", "Debt, non-current", "balance"),
    ("finance_leases", "Finance leases", "balance"), ("operating_leases", "Operating leases", "balance"),
    ("total_liabilities", "Total liabilities", "balance"), ("nci", "Non-controlling interest", "balance"),
    ("equity", "Shareholders' equity", "balance"),
    ("cfo", "Cash from operations", "cashflow"), ("capex", "Capital expenditure", "cashflow"), ("fcf", "Free cash flow", "cashflow"),
]


EDGAR_ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{nodash}/{accn}-index.htm"


@dataclass(frozen=True)
class CellSource:
    tag: str
    accn: str
    form: str
    filed: date | None
    derived: bool
    note: str | None
    url: str | None  # the filing's EDGAR index page


def filing_url(cik: int, accn: str) -> str | None:
    return EDGAR_ARCHIVE.format(cik=cik, nodash=accn.replace("-", ""), accn=accn) if accn and cik else None


@dataclass(frozen=True)
class Column:
    label: str
    kind: str  # FY | Q | TTM
    end: date
    fiscal_year: int
    fiscal_quarter: int | None
    filed: date
    derived: bool  # at least one flow value is computed (e.g. Q4 = FY - 9M) rather than reported
    values: dict[str, float | None]
    sources: dict[str, CellSource] = field(default_factory=dict)  # line key -> filing the value came from (#107)


@dataclass(frozen=True)
class Note:
    line: str
    severity: str
    message: str
    period_end: date | None


@dataclass(frozen=True)
class Statements:
    ticker: str
    name: str
    currency: str
    annual: list[Column]
    quarterly: list[Column]
    ttm: Column | None
    notes: list[Note] = field(default_factory=list)


def _values(p: PeriodData) -> dict[str, float | None]:
    src = {"income": p.income, "balance": p.balance, "cashflow": p.cashflow}
    return {k: getattr(src[s], k) for k, _, s in LINES}


def _column(p: PeriodData, kind: str, cik: int = 0) -> Column:
    pr = p.period
    label = "TTM" if kind == "TTM" else f"Q{pr.fiscal_quarter} FY{pr.fiscal_year}" if kind == "Q" else f"FY{pr.fiscal_year}"
    vals = _values(p)
    src = {k: CellSource(tag=x.tag, accn=x.accn, form=x.form, filed=x.filed, derived=x.derived, note=x.note, url=filing_url(cik, x.accn))
           for k, x in p.sources.items() if vals.get(k) is not None}
    return Column(label=label, kind=kind, end=pr.end, fiscal_year=pr.fiscal_year, fiscal_quarter=pr.fiscal_quarter,
                  filed=pr.filed, derived=pr.derived, values=vals, sources=src)


class FinancialsService:
    def __init__(self, load: Callable[[str], Fundamentals], max_quarters: int = 12) -> None:
        self._load = load
        self._max_q = max_quarters

    def statements(self, ticker: str) -> Statements:
        f = self._load(ticker)
        keys = {k for k, _, _ in LINES}
        notes = [Note(line=x.field, severity=x.severity, message=x.message or x.code, period_end=x.period)
                 for x in f.quality.flags if x.field in keys and x.severity in ("warn", "critical")]
        return Statements(ticker=f.ticker, name=f.name, currency=f.currency,
                          annual=[_column(p, "FY", f.cik) for p in f.annual],
                          quarterly=[_column(p, "Q", f.cik) for p in f.quarterly[-self._max_q:]],
                          ttm=_column(f.ttm, "TTM", f.cik) if f.ttm else None, notes=notes)
