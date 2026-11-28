"""Provenance tree (#107, ADR 030): value per share -> equity -> EV and the equity bridge -> the reported inputs -> the
us-gaap tag and the EDGAR filing it was read from. Built from the same default base-case valuation the headline shows.

A flat node list with child ids (not nested objects): the OpenAPI client generator rejects recursive schemas, and the
UI wants to look nodes up by id anyway. No FastAPI, no I/O of its own (CompanyContextService supplies the data)."""
from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.core.errors import CompanyUnsupported
from app.data.models import FactSource, Fundamentals, PeriodData
from app.engine.dcf import value
from app.engine.inputs import OTHER_INVESTMENT_TAX, BaseInputs
from app.engine.schemas import Assumptions, ValuationResult
from app.services.company_context import CompanyContextService


class ProvSource(BaseModel):
    """The filing fact behind a reported number. `fallback`: a later tag in the field's fallback list, not the preferred concept."""
    tag: str
    accn: str
    form: str
    filed: date | None
    url: str | None  # EDGAR filing index; None when the accession is unknown
    fy: int | None   # fiscal year and period (FY, Q1..Q4) the value covers; a trailing-twelve-months value names its last quarter
    fp: str | None
    fallback: bool
    derived: bool
    note: str | None


class ProvNode(BaseModel):
    id: str
    label: str
    value: float | None
    unit: Literal["usd_m", "usd_per_share", "shares_m"]
    formula: str | None
    children: list[str]
    source: ProvSource | None  # set on leaves read from a filing


class Provenance(BaseModel):
    ticker: str
    root: str
    basis: str
    nodes: list[ProvNode]


def filing_url(cik: int, accn: str) -> str | None:
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}/{accn}-index.htm" if accn else None


class _Builder:
    def __init__(self, f: Fundamentals, base: BaseInputs, a: Assumptions, r: ValuationResult):
        self.f, self.base, self.a, self.r = f, base, a, r
        self.nodes: dict[str, ProvNode] = {}
        ttm = f.ttm
        self.fy = f.annual[-1] if f.annual else None
        self.ttm: PeriodData | None = ttm if ttm and ttm.income.revenue is not None else self.fy  # the engine's own fallback

    def add(self, id: str, label: str, value: float | None, unit: Literal["usd_m", "usd_per_share", "shares_m"] = "usd_m",
            formula: str | None = None, children: list[str] | None = None, src: tuple[PeriodData, str] | None = None) -> str:
        source = None
        if src is not None and (fs := src[0].sources.get(src[1])) is not None:
            source = self._source(fs, src[0])
        self.nodes[id] = ProvNode(id=id, label=label, value=value, unit=unit, formula=formula, children=children or [], source=source)
        return id

    def _source(self, fs: FactSource, p: PeriodData) -> ProvSource:
        per = p.period
        return ProvSource(tag=fs.tag, accn=fs.accn, form=fs.form, filed=fs.filed, url=filing_url(self.f.cik, fs.accn), fy=per.fiscal_year,
                          fp=f"Q{per.fiscal_quarter}" if per.kind == "Q" and per.fiscal_quarter else "FY", fallback=fs.fallback,
                          derived=fs.derived, note=fs.note)

    def bal(self, field: str, id: str, label: str) -> str | None:
        """A balance-sheet leaf: the latest quarter, else the latest 10-K (pension and preferred are often annual only). None when zero."""
        for p in (self.ttm, self.fy):
            v = getattr(p.balance, field, None) if p else None
            if v and p:
                return self.add(id, label, v / 1e6, src=(p, field))
        return None

    def group(self, id: str, label: str, total: float, parts: list[str | None], formula: str | None = None) -> str | None:
        return self.add(id, label, total, formula=formula, children=[p for p in parts if p]) if total else None

    def build(self) -> Provenance:
        a, r, base = self.a, self.r, self.base
        b = r.bridge
        pct = lambda x: f"{x:.2%}"  # noqa: E731

        def rev(id: str) -> list[str]:
            return [self.add(id, "Revenue, trailing twelve months (forecast starting point)", base.revenue_ttm, src=(self.ttm, "revenue"))] if self.ttm else []

        pv_fcff = self.add("pv_fcff", f"PV of forecast free cash flow ({a.horizon_years} years)", r.sum_pv_fcff,
                           formula=f"sum of FCFF(t) / (1 + WACC)^t with WACC {pct(a.wacc)}; revenue grows {pct(a.revenue_growth_y1)} in year 1 "
                                   f"and the EBIT margin moves to {pct(a.ebit_margin_target)}", children=rev("rev_fcff"))
        tv = (f"FCFF(N+1) / (WACC - g) discounted {a.horizon_years} years; g {pct(a.terminal_growth)}" if a.terminal_method == "gordon"
              else f"EBITDA(N) x {a.exit_ebitda_multiple:g} exit multiple, discounted {a.horizon_years} years")
        pv_tv = self.add("pv_tv", "PV of terminal value", r.terminal.pv_tv, formula=tv, children=rev("rev_tv"))
        ev = self.add("ev", "Enterprise value", r.enterprise_value, formula="PV of forecast FCFF + PV of terminal value", children=[pv_fcff, pv_tv])
        debt = self.group("debt", "Debt (deducted)", b.debt, [self.bal("debt_current", "debt_current", "Current debt"),
                                                              self.bal("debt_noncurrent", "debt_noncurrent", "Long-term debt")])
        fin_in_debt = any(x.code == "finance_leases_in_debt" for x in self.f.quality.flags)
        leases = self.group("leases", "Leases (deducted)", b.leases,
                            [self.bal("operating_leases", "op_leases", "Operating lease liabilities"),
                             None if fin_in_debt else self.bal("finance_leases", "fin_leases", "Finance lease liabilities")],
                            formula="leases are debt (ADR 009)")
        cash = self.group("cash", "Cash and investments (added)", b.cash_and_investments,
                          [self.bal("cash", "cash_only", "Cash and equivalents"), self.bal("short_term_investments", "st_inv", "Short-term investments"),
                           self.bal("long_term_securities", "lt_sec", "Long-term securities")])
        pension = self.add("pension", "Pension deficit, after tax (deducted)", b.pension_deficit_after_tax,
                           formula="net pension liability x (1 - tax rate)") if b.pension_deficit_after_tax else None
        book = self.bal("equity_investments", "equity_inv", "Equity-method investments (book value)")
        other, carrying = None, self.bal("other_investments", "other_inv_carrying", "Non-traded investments (carrying value)")
        if carrying:
            other = self.add("other_inv", "Non-traded investments, after tax", (self.nodes[carrying].value or 0.0) * (1 - OTHER_INVESTMENT_TAX),
                             formula=f"carrying value x (1 - {OTHER_INVESTMENT_TAX:.0%}, assumed tax)", children=[carrying])
        stakes = self.group("stakes", "Investments and equity-method stakes (added)", b.equity_investments, [book, other])
        items = [debt, leases, self.bal("nci", "nci", "Minorities (deducted)") if b.minorities else None,
                 self.bal("preferred", "preferred", "Preferred stock (deducted)") if b.preferred else None, pension, cash, stakes]
        bridge = self.add("bridge", "Enterprise value to equity bridge", b.net_adjustments,
                          formula="- debt - leases - minorities - preferred - pension + cash + investments", children=[i for i in items if i])
        equity = self.add("equity", "Equity value", r.equity_value, formula="Enterprise value + bridge", children=[ev, bridge])
        q = next((q for q in reversed(self.f.quarterly) if q.income.diluted_shares), None)
        sh_note = "; adjusted for a split or the market-cap share count (see warnings)" if any("share count" in w for w in base.warnings) else ""
        shares = self.add("shares", "Diluted shares (millions)", base.diluted_shares, "shares_m", "latest weighted-average diluted shares" + sh_note,
                          src=(q, "diluted_shares") if q else None)
        root = self.add("vps", "Value per share", r.value_per_share, "usd_per_share", "Equity value / diluted shares", children=[equity, shares])
        return Provenance(ticker=self.f.ticker, root=root, nodes=list(self.nodes.values()),
                          basis="Base scenario with default assumptions, not the sliders. Amounts are USD millions unless marked.")


def build(f: Fundamentals, base: BaseInputs, a: Assumptions) -> Provenance:
    return _Builder(f, base, a, value(base, a, reverse=False)).build()


class ProvenanceService:
    def __init__(self, companies: CompanyContextService):
        self.companies = companies

    def get(self, ticker: str) -> Provenance:
        c = self.companies.ready(ticker)
        if c.is_ri or not isinstance(c.base, BaseInputs):
            raise CompanyUnsupported("provenance is available for FCFF (non-financial) companies only")
        a = Assumptions.model_validate(c.payload["default_assumptions"]["base"])
        return build(self.companies.market.fundamentals(ticker), c.base, a)
