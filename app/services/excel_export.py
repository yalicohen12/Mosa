"""Excel export service (#117, ADR 019): picks the company's inputs and provenance and hands them to the pure workbook
builder. No FastAPI, no data access beyond the company context service."""
from datetime import date

from app.core.errors import InvalidInput
from app.engine.residual_income import RIAssumptions
from app.engine.schemas import Assumptions
from app.export.xlsx import ExportMeta, build_workbook
from app.services.company_context import CompanyContextService, Payload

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
        meta = ExportMeta(ticker=p["ticker"], name=p.get("name"), as_of=day, engine_version=self._engine_version,
                          data_lines=_data_lines(p), provenance=sorted((str(k), str(v)) for k, v in prov.items()))
        return f"{p['ticker']}-{day}-dcf.xlsx", build_workbook(c.base, a, meta)
