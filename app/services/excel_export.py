"""Excel export service (#117, ADR 019): picks the company's inputs and provenance and hands them to the pure workbook
builder. No FastAPI, no data access beyond the company context service."""
from datetime import date

from app.core.errors import InvalidInput
from app.data.models import Fundamentals
from app.engine.residual_income import RIAssumptions
from app.engine.schemas import Assumptions
from app.export.xlsx import ExportMeta, build_workbook
from app.services.company_context import CompanyContextService, Payload
from app.services.financials import filing_url

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _data_lines(p: Payload) -> list[tuple[str, str]]:
    dv = p.get("data_version") or {}
    lines = [("Normalizer version", str(dv.get("normalizer", "")))]
    f = dv.get("latest_filing")
    if isinstance(f, dict):
        q = f" Q{f['fiscal_quarter']}" if f.get("fiscal_quarter") else ""
        lines.append(("Latest filing in the numbers", f"{f.get('form')} FY{f.get('fiscal_year')}{q}, period ended {f.get('period_end')}, filed {f.get('filed')}"))
    lines += [("Fundamentals checked", str(dv.get("fundamentals_as_of", ""))), ("Price date", str(dv.get("prices_as_of") or p.get("as_of") or ""))]
    return lines


# reported inputs the DCF starts from (TTM flows, latest-quarter balance sheet), in workbook order
INPUT_LINES: list[tuple[str, str]] = [
    ("revenue", "Revenue"), ("ebit", "Operating income (EBIT)"), ("da", "Depreciation & amortization"),
    ("sbc", "Stock-based compensation"), ("interest_expense", "Interest expense"), ("pretax_income", "Pretax income"),
    ("income_tax", "Income tax"), ("capex", "Capital expenditure"), ("cash", "Cash & equivalents"),
    ("short_term_investments", "Short-term investments"), ("long_term_securities", "Long-term securities"),
    ("debt_current", "Debt, current"), ("debt_noncurrent", "Debt, non-current"), ("finance_leases", "Finance leases"),
    ("operating_leases", "Operating leases"), ("nci", "Non-controlling interest"), ("diluted_shares", "Diluted shares"),
]


def filing_lines(f: Fundamentals) -> list[tuple[str, str, str | None]]:
    """(input, "XBRL tag, form filed date, accession[; how it was computed]", EDGAR link) for each reported input (#107)."""
    p = f.ttm or (f.annual[-1] if f.annual else None)
    if p is None:
        return []
    when = "TTM" if p is f.ttm else f"FY{p.period.fiscal_year}"
    out = []
    for key, label in INPUT_LINES:
        s = p.sources.get(key)
        if s is None:
            continue
        flow = key not in ("cash", "short_term_investments", "long_term_securities", "debt_current", "debt_noncurrent",
                           "finance_leases", "operating_leases", "nci")
        text = f"{s.tag}, {s.form} filed {s.filed}, accession {s.accn}" + (f"; computed: {s.note}" if s.derived and s.note else "")
        out.append((f"{label} ({when if flow else 'balance sheet ' + str(p.period.end)})", text, filing_url(f.cik, s.accn)))
    return out


class ExcelExportService:
    def __init__(self, companies: CompanyContextService, engine_version: str, today: date | None = None) -> None:
        self._companies, self._engine_version, self._today = companies, engine_version, today

    def workbook(self, ticker: str, a: Assumptions | RIAssumptions) -> tuple[str, bytes]:
        """-> (file name, .xlsx bytes) for a DCF company valued with `a`."""
        c = self._companies.ready(ticker)
        if c.is_ri or not isinstance(a, Assumptions):
            raise InvalidInput("Excel export covers DCF companies; residual-income valuations can be exported as .mosa.json",
                               code="unsupported_model")
        p = c.payload
        day = (self._today or date.today()).isoformat()
        prov = p.get("default_provenance") or {}
        try:
            filings = filing_lines(self._companies.market.fundamentals(ticker.upper()))
        except Exception:  # noqa: BLE001 - provenance is best effort; the workbook must still export
            filings = []
        meta = ExportMeta(ticker=p["ticker"], name=p.get("name"), as_of=day, engine_version=self._engine_version,
                          data_lines=_data_lines(p), provenance=sorted((str(k), str(v)) for k, v in prov.items()), filings=filings)
        return f"{p['ticker']}-{day}-dcf.xlsx", build_workbook(c.base, a, meta)
