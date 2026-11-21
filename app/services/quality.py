"""Quality scores service (#105, ADR 019): picks the company's normalised annual periods and its market cap and runs the
pure engine scores. No HTTP, no SQL."""
from app.core.errors import CompanyUnsupported
from app.engine.quality import QualityReport, report
from app.services.company_context import CompanyContextService


class QualityService:
    def __init__(self, companies: CompanyContextService):
        self.companies = companies

    def report(self, ticker: str) -> QualityReport:
        c = self.companies.ready(ticker)
        if c.is_ri:
            raise CompanyUnsupported("quality scores (Altman, Beneish, Piotroski) are not meaningful for banks and insurers")
        f = self.companies.market.fundamentals(ticker)
        price = c.payload.get("price")
        shares = f.shares_outstanding or (f.annual[-1].income.diluted_shares if f.annual else None)
        mcap = float(price) * shares if isinstance(price, (int, float)) and shares else None
        try:
            return report(f, mcap)
        except ValueError as e:
            raise CompanyUnsupported(str(e)) from e
