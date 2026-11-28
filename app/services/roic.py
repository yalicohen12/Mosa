"""ROIC tree service (#118, ADR 019): the company's normalised annual periods into the pure engine tree. No HTTP, no SQL."""
from app.core.errors import CompanyUnsupported
from app.engine.roic import RoicTree, roic_tree
from app.services.company_context import CompanyContextService


class RoicService:
    def __init__(self, companies: CompanyContextService):
        self.companies = companies

    def tree(self, ticker: str) -> RoicTree:
        c = self.companies.ready(ticker)
        if c.is_ri:
            raise CompanyUnsupported("ROIC is not meaningful for banks and insurers: debt and deposits are their raw material")
        f = self.companies.market.fundamentals(ticker)
        if len(f.annual) < 2:
            raise CompanyUnsupported("ROIC needs at least two fiscal years of filings")
        return roic_tree(f)
