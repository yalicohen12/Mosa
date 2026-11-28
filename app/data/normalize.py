"""companyfacts JSON -> Fundamentals. Pure: no I/O. See docs/specs/phase-1-data-layer.md section 3 and docs/data/tag-mapping.md."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from typing import NamedTuple

from app.data.errors import NoFinancials
from app.data.models import (BalanceSheet, CashFlow, FactSource, FinPeriod, Financials, Flag, Fundamentals, IncomeStmt, Period, PeriodData,
                              Quality)
from app.data.overrides import DEBT_SECURITIES_OUTSIDE_CASH
from app.engine.fundamentals import AnnualFigure, build_ttm  # noqa: F401  (build_ttm re-exported: app.data.multiples)

FORMS = {"10-K", "10-K/A", "10-Q", "10-Q/A"}
FORM_RANK = {"10-K/A": 3, "10-K": 2, "10-Q/A": 1, "10-Q": 0}
CLASSES = {"Q": (80, 100), "H1": (170, 195), "M9": (260, 285), "FY": (350, 380)}

# Duration fields: ordered tag fallback, chosen PER PERIOD (history stitches across tag changes).
DUR = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues", "SalesRevenueNet",
                "RevenueFromContractWithCustomerIncludingAssessedTax",
                # last resorts, chosen per period only when no total tag exists: PFE 2014-15 tagged total revenue only as
                # goods sales; utilities (DUK 2017) only as regulated + unregulated operating revenue
                "SalesRevenueGoodsNet", "RegulatedAndUnregulatedOperatingRevenue"],
    "cogs": ["CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold",
             "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization"],
    "gross_reported": ["GrossProfit"],
    "ebit": ["OperatingIncomeLoss"],
    "da": ["DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet",
           "DepreciationAndAmortization"],
    # D&A components, used only when no combined D&A tag exists (MSFT, AVGO, ORCL, AMD report them as separate lines).
    # OtherDepreciationAndAmortization already includes depreciation (AMD), so the larger of the two is taken, never the sum.
    "da_dep": ["OtherDepreciationAndAmortization", "Depreciation"],
    "da_intang": ["AmortizationOfIntangibleAssets"],
    "sbc": ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
    "sga": ["SellingGeneralAndAdministrativeExpense"],  # quality scores (#105, Beneish SGAI)
    "interest_expense": ["InterestExpenseNonoperating", "InterestExpense", "InterestExpenseDebt", "InterestAndDebtExpense"],
    "pretax_income": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                      "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"],
    "income_tax": ["IncomeTaxExpenseBenefit"],
    "net_income": ["NetIncomeLoss", "ProfitLoss"],  # ProfitLoss includes NCI; CAT FY2025 10-K only has this
    "diluted_shares": ["WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfSharesOutstandingBasic"],
    # shares left out of diluted EPS because they would raise it (loss-makers exclude all awards): a dilution risk the
    # weighted diluted count does not carry. Award counts by type are dimensional in XBRL and absent from companyfacts.
    "antidilutive": ["AntidilutiveSecuritiesExcludedFromComputationOfEarningsPerShareAmount"],
    "cfo": ["NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
}
INST = {
    "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashAndDueFromBanks",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "short_term_investments": ["MarketableSecuritiesCurrent", "ShortTermInvestments", "OtherShortTermInvestments"],
    "long_term_securities": ["MarketableSecuritiesNoncurrent", "AvailableForSaleSecuritiesDebtSecuritiesNoncurrent"],  # AAPL ~$90B; counted as cash-like
    "debt_current_total": ["DebtCurrent"],
    "ltd_current": ["LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent"],
    "st_borrowings": ["ShortTermBorrowings"],
    "commercial_paper": ["CommercialPaper"],
    "ltd_noncurrent": ["LongTermDebtNoncurrent"],
    "ltd_cap_lease": ["LongTermDebtAndCapitalLeaseObligations"],
    "ltd_total": ["LongTermDebt", "LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities"],
    "notes_current": ["NotesPayableCurrent"],  # ORCL 10-Qs tag current notes only under this
    "ltd_notes": ["LongTermNotesPayable"],  # noncurrent notes; ORCL reports its ~$122B of bonds only under this tag
    "debt_combined": ["DebtLongtermAndShorttermCombinedAmount"],  # total debt, current + noncurrent  # CVX reports only the latter in recent quarters
    "finance_lease": ["FinanceLeaseLiability"],
    "finance_lease_c": ["FinanceLeaseLiabilityCurrent"],
    "finance_lease_nc": ["FinanceLeaseLiabilityNoncurrent"],
    "op_lease": ["OperatingLeaseLiability"],
    "op_lease_c": ["OperatingLeaseLiabilityCurrent"],
    "op_lease_nc": ["OperatingLeaseLiabilityNoncurrent"],
    "equity_method_inv": ["EquityMethodInvestments"],
    # stakes without a market price (measurement alternative): by definition not equity-method and not marketable securities
    "equity_nonmarketable": ["EquitySecuritiesWithoutReadilyDeterminableFairValueAmount"],
    "debt_sec_outside": ["AvailableForSaleSecuritiesDebtSecurities"],  # read only as overrides.DEBT_SECURITIES_OUTSIDE_CASH allows
    # pension and retiree-medical obligations as recognised on the balance sheet (noncurrent), net of overfunded plan assets
    "pension_liab_all": ["PensionAndOtherPostretirementDefinedBenefitPlansLiabilitiesNoncurrent",
                         "PensionAndOtherPostretirementAndPostemploymentBenefitPlansLiabilitiesNoncurrent"],
    "pension_liab_db": ["DefinedBenefitPensionPlanLiabilitiesNoncurrent"],
    "opeb_liab": ["OtherPostretirementDefinedBenefitPlanLiabilitiesNoncurrent"],
    "postemployment_liab": ["PostemploymentBenefitsLiabilityNoncurrent"],
    "pension_assets": ["DefinedBenefitPlanAssetsForPlanBenefitsNoncurrent"],
    "pension_funded": ["DefinedBenefitPlanFundedStatusOfPlan"],
    "total_assets": ["Assets"],
    "total_liabilities": ["Liabilities"],
    "l_and_e": ["LiabilitiesAndStockholdersEquity"],
    "equity": ["StockholdersEquity"],
    "equity_incl_nci": ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "nci": ["MinorityInterest", "NonredeemableNoncontrollingInterest"],
    "nci_redeemable": ["RedeemableNoncontrollingInterestEquityCarryingAmount",
                       "TemporaryEquityCarryingAmountIncludingPortionAttributableToNoncontrollingInterests"],  # mezzanine (UBER)
    "current_assets": ["AssetsCurrent"],
    "current_liabilities": ["LiabilitiesCurrent"],
    # quality scores (#105): Altman, Beneish, Piotroski inputs
    "receivables": ["AccountsReceivableNetCurrent", "ReceivablesNetCurrent", "AccountsNotesAndLoansReceivableNetCurrent"],
    "ppe_net": ["PropertyPlantAndEquipmentNet", "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization"],
    "retained_earnings": ["RetainedEarningsAccumulatedDeficit"],
}
# Residual-income (financials) tags; kept out of the FCFF loops via RI_FIELDS. Only the core ones feed the valuation.
RI_DUR = {
    "ni_common": ["NetIncomeLossAvailableToCommonStockholdersBasic", "NetIncomeLossAvailableToCommonStockholdersDiluted"],
    "pref_div": ["PreferredStockDividendsIncomeStatementImpact", "DividendsPreferredStock", "DividendsPreferredStockCash"],
    "buybacks": ["PaymentsForRepurchaseOfCommonStock"],
    "dividends": ["PaymentsOfDividendsCommonStock", "PaymentsOfOrdinaryDividends", "PaymentsOfDividends",
                  "DividendsCommonStockCash"],
    "nii": ["InterestIncomeExpenseNet"],
    "provision": ["ProvisionForLoanLeaseAndOtherLosses", "ProvisionForCreditLosses", "CreditLossExpenseReversal", "ProvisionForLoanAndLeaseLosses"],
}
RI_INST = {
    "preferred": ["PreferredStockValue", "PreferredStockIncludingAdditionalPaidInCapitalNetOfDiscount"],
    "goodwill": ["Goodwill"],
    "intangibles": ["IntangibleAssetsNetExcludingGoodwill", "FiniteLivedIntangibleAssetsNet"],
    "deposits": ["Deposits"],
    "loans": ["LoansAndLeasesReceivableNetReportedAmount", "LoansAndLeasesReceivableNetOfDeferredIncome",
              "FinancingReceivableExcludingAccruedInterestAfterAllowanceForCreditLoss"],
}
# Non-operating items removed from DERIVED EBIT only (pretax + interest); signed as reported (gain/income +, loss -), each subtracted when its tag exists.
ADJ = {
    "adj_equity_income": ["IncomeLossFromEquityMethodInvestments"],
    "adj_gain_ppe": ["GainLossOnSaleOfPropertyPlantEquipment", "GainLossOnDispositionOfAssets", "GainLossOnSaleOfPropertyPlantEquipmentAndOtherAssets"],
    "adj_gain_business": ["GainLossOnSaleOfBusiness", "GainLossOnDispositionOfBusiness"],
    "adj_gain_invest": ["GainLossOnSaleOfInvestments", "GainLossOnSaleOfEquityInvestments", "GainLossOnInvestments"],
    "adj_invest_income": ["InvestmentIncomeInterest", "InvestmentIncomeInterestAndDividend"],
}
DUR.update(RI_DUR)
DUR.update(ADJ)
INST.update(RI_INST)
RI_FIELDS = {*RI_DUR, *RI_INST}
MAX_PICK = {"cogs", "da_dep"}  # some filers tag a small sub-item under the first tag (CAT: 49M vs CostOfRevenue 44.8B) -> take the largest
CORE = ["revenue", "net_income", "cfo", "ebit", "pretax_income"]  # fields that define fiscal periods
DA_PARTS = ("da_dep", "da_intang")
FLOW = ["revenue", "cogs", "ebit", "da", *DA_PARTS, "sbc", "sga", "interest_expense", "pretax_income", "income_tax",
        "net_income", "diluted_shares", "cfo", "capex", "gross_reported", *ADJ]


class Row(NamedTuple):
    val: float
    filed: date
    first: date
    tag: str
    start: date | None
    form: str = ""
    accn: str = ""


def _d(s: str) -> date:
    return date.fromisoformat(s)


def _cls(start: date | None, end: date) -> str | None:
    if start is None:
        return None
    days = (end - start).days
    return next((c for c, (lo, hi) in CLASSES.items() if lo <= days <= hi), None)


def build_index(facts: dict) -> dict[str, dict[date, list[Row]]]:
    """Extract + dedupe (spec 3.1/3.2): tag -> end -> rows. Latest `filed` wins per (tag,start,end); first_filed = earliest."""
    wanted = {t for tags in (*DUR.values(), *INST.values()) for t in tags}
    gaap = facts.get("facts", {}).get("us-gaap", {})
    out: dict[str, dict[date, list[Row]]] = {}
    for tag in wanted & gaap.keys():
        best: dict[tuple, tuple] = {}
        first: dict[tuple, date] = {}
        for unit in ("USD", "shares"):
            for r in gaap[tag]["units"].get(unit, []):
                if r.get("form") not in FORMS or "end" not in r:
                    continue
                key = (r.get("start"), r["end"])
                filed = _d(r["filed"])
                first[key] = min(first.get(key, filed), filed)
                fy_len = bool(r.get("start")) and 350 <= (_d(r["end"]) - _d(r["start"])).days <= 380
                rank = (not fy_len or r["form"].startswith("10-K"), filed, FORM_RANK[r["form"]])  # a bad FY-length 10-Q row must not shadow the 10-K (FIX revenue)
                if key not in best or rank > best[key][0]:
                    best[key] = (rank, r["val"], filed, r["form"], r.get("accn", ""))
        byend: dict[date, list[Row]] = defaultdict(list)
        for (s, e), (rank, val, filed, form, accn) in sorted(best.items(), key=lambda kv: (kv[0][1], kv[0][0] or "")):
            row = Row(float(val), filed, first[(s, e)], tag, _d(s) if s else None, form, accn)
            # comparatives in later filings start a day off (10-01 vs 09-30): same period, merge (latest value, earliest first_filed)
            twin = next((i for i, o in enumerate(byend[_d(e)]) if o.start and row.start and abs((o.start - row.start).days) <= 3), None)
            if twin is None:
                byend[_d(e)].append(row)
            else:
                o = byend[_d(e)][twin]
                keep = row if row.filed > o.filed else o
                byend[_d(e)][twin] = keep._replace(first=min(o.first, row.first))
        out[tag] = byend
    return out


# tags that are only ever a fallback for their field (a field's first tag is the preferred concept)
FALLBACK_TAGS = {t for tags in (*DUR.values(), *INST.values()) for t in tags[1:]} - {tags[0] for tags in (*DUR.values(), *INST.values())}

# balance-sheet field -> INST names that can feed it (first hits recorded while the balance sheet is built)
BAL_SOURCES: dict[str, tuple[str, ...]] = {
    "cash": ("cash",), "short_term_investments": ("short_term_investments",), "long_term_securities": ("long_term_securities",),
    "debt_current": ("debt_current_total", "ltd_current", "st_borrowings", "commercial_paper", "notes_current"),
    "debt_noncurrent": ("ltd_noncurrent", "ltd_cap_lease", "ltd_total", "ltd_notes", "debt_combined"),
    "finance_leases": ("finance_lease", "finance_lease_c", "finance_lease_nc"),
    "operating_leases": ("op_lease", "op_lease_c", "op_lease_nc"),
    "total_assets": ("total_assets",), "total_liabilities": ("total_liabilities", "l_and_e"),
    "equity": ("equity", "equity_incl_nci"), "nci": ("nci", "nci_redeemable"),
    "current_assets": ("current_assets",), "current_liabilities": ("current_liabilities",),
    "preferred": ("preferred",), "equity_investments": ("equity_method_inv",),
    "other_investments": ("equity_nonmarketable", "debt_sec_outside"),
    "receivables": ("receivables",), "ppe_net": ("ppe_net",), "retained_earnings": ("retained_earnings",),
}


def _src(rows: list[Row], exact: float | None = None, note: str | None = None) -> FactSource:
    """Source of a value read from `rows`: the latest-filed fact; derived when several facts (or an adjustment) made it."""
    r = max(rows, key=lambda x: x.filed)
    derived = len(rows) > 1 or (exact is not None and abs(exact - r.val) > 0.5)
    return FactSource(tag=" + ".join(dict.fromkeys(x.tag for x in rows)) if len(rows) > 1 else r.tag, accn=r.accn, form=r.form,
                      filed=r.filed, fallback=any(x.tag in FALLBACK_TAGS for x in rows), derived=derived or note is not None, note=note)


# income/cash-flow field -> FLOW field(s) its value is read from
FLOW_SOURCES: dict[str, tuple[str, ...]] = {
    "revenue": ("revenue",), "cogs": ("cogs",), "ebit": ("ebit",), "da": ("da",), "sbc": ("sbc",),
    "interest_expense": ("interest_expense",), "pretax_income": ("pretax_income",), "income_tax": ("income_tax",),
    "net_income": ("net_income",), "diluted_shares": ("diluted_shares",), "cfo": ("cfo",), "capex": ("capex",),
    "sga": ("sga",),
}


def _flow_sources(rows: dict[str, list[Row]], inc: IncomeStmt, cf: CashFlow) -> dict[str, FactSource]:
    out: dict[str, FactSource] = {}
    for fld, keys in FLOW_SOURCES.items():
        v = getattr(inc, fld, None) if fld in IncomeStmt.model_fields else getattr(cf, fld, None)
        if v is None:
            continue
        if fld == "da" and not rows.get("da"):  # built from components (no combined D&A tag)
            got = [r for k in ("da_dep", "da_intang") for r in rows.get(k, [])]
            if got:
                out[fld] = _src(got, note="depreciation + intangible amortization")
            continue
        if fld == "ebit" and not rows.get("ebit"):  # derived: pretax + interest - non-operating items
            got = [r for k in ("pretax_income", "interest_expense") for r in rows.get(k, [])]
            if got:
                out[fld] = _src(got, note="pretax income + interest expense, less non-operating items")
            continue
        got = [r for k in keys for r in rows.get(k, [])]
        if got:
            note = "derived from year-to-date facts" if len(got) > 1 else None
            out[fld] = _src(got, note=note)
    return out


class _Ctx:
    def __init__(self, facts: dict, debt_securities_since: date | None = None):
        self.debt_securities_since = debt_securities_since
        self.idx = build_index(facts)
        self.flags: list[Flag] = []
        self.tags_used: dict[str, str] = {}
        self.inst_log: dict[str, Row] | None = None  # set while balance_with_sources records which facts were read

    # ---- durations
    def dur(self, field: str, end: date, cls: str, start: date | None = None) -> Row | None:
        lo, hi = CLASSES[cls]
        found = []
        for tag in DUR[field]:
            for row in self.idx.get(tag, {}).get(end, []):
                if row.start and lo <= (end - row.start).days <= hi and (start is None or abs((row.start - start).days) <= 3) \
                        and (cls != "FY" or row.form.startswith("10-K")):  # 10-Qs also carry trailing-12-month rows (AMZN)
                    if field not in MAX_PICK:
                        return row
                    found.append(row)
        return max(found, key=lambda r: r.val) if found else None

    def first_known(self, end: date) -> date | None:
        """Earliest filing in which ANY core tag reported a period ending `end` (the tag we pick may only exist in later comparatives)."""
        firsts = [r.first for f in CORE for tag in DUR[f] for r in self.idx.get(tag, {}).get(end, [])]
        return min(firsts) if firsts else None

    # ---- instants
    def inst(self, name: str, end: date) -> Row | None:
        for tag in INST[name]:
            byend = self.idx.get(tag, {})
            cands = [e for e in byend if abs((e - end).days) <= 7 and any(r.start is None for r in byend[e])]
            if cands:
                e = min(cands, key=lambda x: abs((x - end).days))
                row = next(r for r in byend[e] if r.start is None)
                if self.inst_log is not None:
                    self.inst_log[name] = row
                return row
        return None

    def balance_with_sources(self, end: date) -> tuple[BalanceSheet, dict[str, FactSource]]:
        """The balance sheet at `end` plus, per field, the filing fact(s) it was read from (#107)."""
        self.inst_log = {}
        try:
            b = self.balance(end)
            log = self.inst_log
        finally:
            self.inst_log = None
        out: dict[str, FactSource] = {}
        for fld, names in BAL_SOURCES.items():
            rows = [log[n] for n in names if n in log]
            v = getattr(b, fld)
            if rows and v is not None:
                out[fld] = _src(rows, exact=v)
        return b, out

    def balance(self, end: date, record: bool = False) -> BalanceSheet:
        g = lambda n: (r.val if (r := self.inst(n, end)) else None)  # noqa: E731
        used = {}

        def first_of(*names):
            for n in names:
                r = self.inst(n, end)
                if r:
                    used[n] = r.tag
                    return r.val
            return None

        def total(*names):
            vals = [first_of(*n) if isinstance(n, tuple) else first_of(n) for n in names]
            vals = [v for v in vals if v is not None]
            return sum(vals) if vals else None

        dc = first_of("debt_current_total")
        if dc is None:  # DebtCurrent already includes CP -> use alone; otherwise sum components (no double count)
            dc = total(("ltd_current",), "st_borrowings", "commercial_paper")
        if dc is None:
            dc = first_of("notes_current")
        dnc = first_of("ltd_noncurrent")
        if dnc is None and (v := first_of("ltd_cap_lease")) is not None:
            dnc = v
            if record:
                self.flags.append(Flag(code="finance_leases_in_debt", field="debt_noncurrent", message="debt tag includes capital leases"))
        if dnc is None and (v := first_of("ltd_total")) is not None:
            # LongTermDebt is the total incl. its current portion; subtract only that portion, not CP/borrowings
            dnc = v - (first_of("ltd_current") or dc or 0.0)
        if dnc is None and (v := first_of("ltd_notes")) is not None:
            dnc = v
        if dnc is None and (v := first_of("debt_combined")) is not None:
            dnc = v - (dc or 0.0)
        fl = first_of("finance_lease")
        if fl is None:
            fl = total("finance_lease_c", "finance_lease_nc")
        ol = first_of("op_lease")
        if ol is None:
            ol = total("op_lease_c", "op_lease_nc")
        nci_perm = g("nci")
        red = g("nci_redeemable")
        nci = None if nci_perm is None and red is None else (nci_perm or 0.0) + (red or 0.0)
        eq = g("equity")
        if eq is None and (e2 := g("equity_incl_nci")) is not None:
            eq = e2 - (nci_perm or 0.0)
        tl = g("total_liabilities")
        if tl is None and (le := g("l_and_e")) is not None and eq is not None:
            tl = le - eq - (nci or 0.0)
        pl = first_of("pension_liab_all")
        if pl is None:
            pl = total("pension_liab_db", "opeb_liab")
        if pl is None:
            pl = first_of("postemployment_liab")
        pa = first_of("pension_assets")
        if pl is None and pa is None:
            fs = first_of("pension_funded")  # funded status: assets - obligation, < 0 = deficit
            pen = None if fs is None else -fs
        else:
            pen = (pl or 0.0) - (pa or 0.0)
        extra = ("equity_nonmarketable", "debt_sec_outside") if self.debt_securities_since and end >= self.debt_securities_since else ("equity_nonmarketable",)
        bs = BalanceSheet(other_investments=total(*extra), cash=first_of("cash"), short_term_investments=first_of("short_term_investments"), long_term_securities=first_of("long_term_securities"),
                          debt_current=dc, debt_noncurrent=dnc, finance_leases=fl, operating_leases=ol,
                          total_assets=g("total_assets"), total_liabilities=tl, equity=eq, nci=nci,
                          current_assets=g("current_assets"), current_liabilities=g("current_liabilities"),
                          preferred=g("preferred"), equity_investments=g("equity_method_inv"), pension_net_liability=pen,
                          receivables=first_of("receivables"), ppe_net=first_of("ppe_net"), retained_earnings=first_of("retained_earnings"))
        if record:
            self.tags_used.update({f"balance.{k}": v for k, v in used.items()})
        return bs


DEBT_CARRY_DAYS = 400  # a debt line last reported within about a year (one 10-K plus three 10-Qs) is carried forward


def carry_forward_debt(annual: list[PeriodData], quarterly: list[PeriodData], flags: list[Flag]) -> None:
    """Fill a quarter's missing debt line from the latest earlier filing that reported it.

    Some filers tag a debt line only in the 10-K (ORCL: ~$122B of long-term notes appear in the annual balance sheet,
    while its 10-Qs tag only the current notes). Leaving the quarter's line empty values the company as nearly
    debt-free, because the valuation starts from the latest quarter's balance sheet. A line that was reported within
    DEBT_CARRY_DAYS is carried forward and flagged on the latest quarter; older gaps stay empty (and `debt_missing`
    or `missing:total_debt` still fire).
    """
    periods = sorted(annual + quarterly, key=lambda p: (p.period.end, p.period.kind != "FY"))
    last: dict[str, tuple[float, date, FactSource | None]] = {}
    latest_q = quarterly[-1] if quarterly else None
    for p in periods:
        b = p.balance
        for fld in ("debt_current", "debt_noncurrent"):
            v = getattr(b, fld)
            if v is not None:
                last[fld] = (v, p.period.end, p.sources.get(fld))
            elif p.period.kind != "FY" and fld in last and last[fld][0] > 0 \
                    and (p.period.end - last[fld][1]).days <= DEBT_CARRY_DAYS:
                val, src, fs = last[fld]
                setattr(b, fld, val)
                if fs is not None:
                    p.sources[fld] = fs.model_copy(update={"derived": True, "note": f"not tagged in this filing; carried from {src}"})
                if p is latest_q:
                    flags.append(Flag(code="debt_carried_forward", severity="warn", field=fld, period=p.period.end,
                                      message=f"{fld} not tagged in this filing; using {val:,.0f} from the period ended {src}"))


def _fiscal_label(end: date) -> int:
    return end.year - 1 if end.month <= 2 else end.year


def _fy_list(ctx: _Ctx) -> list[tuple[date, date]]:
    """[(start, end)] of fiscal years, oldest first."""
    fy: dict[date, date] = {}
    for f in CORE:
        for tag in DUR[f]:
            for end, rows in ctx.idx.get(tag, {}).items():
                for r in rows:
                    if _cls(r.start, end) == "FY" and r.form.startswith("10-K"):
                        fy.setdefault(end, r.start)
    return sorted((s, e) for e, s in fy.items())


def _quarter_ends(ctx: _Ctx, s: date) -> dict[int, date]:
    """Most common end date of the Q1 / H1 / M9 rows that start at fiscal-year start s."""
    cnt: dict[str, Counter] = {c: Counter() for c in ("Q", "H1", "M9")}
    for f in CORE:
        for tag in DUR[f]:
            for end, rows in ctx.idx.get(tag, {}).items():
                for r in rows:
                    c = _cls(r.start, end)
                    if c in cnt and abs((r.start - s).days) <= 3:
                        cnt[c][end] += 1
    return {k: cnt[c].most_common(1)[0][0] for k, c in ((1, "Q"), (2, "H1"), (3, "M9")) if cnt[c]}


def _flow_period(ctx: _Ctx, s: date, ends: dict[int, date], k: int, fy_end: date | None):
    """Return ({field: value}, filed, first_filed, derived, flags) for fiscal quarter k of the year starting s."""
    vals: dict[str, float | None] = {}
    used: dict[str, list[Row]] = {}
    filed, first, derived = [], [], False
    sh_filed = None
    shares_approx = False
    for f in FLOW:
        v = None
        rows: list[Row] = []
        cum = lambda c, e: ctx.dur(f, e, c, s) if e else None  # noqa: E731
        q1, h1, m9 = cum("Q", ends.get(1)), cum("H1", ends.get(2)), cum("M9", ends.get(3))
        fy = cum("FY", fy_end)
        if k == 1:
            rows = [q1] if q1 else []
        elif k in (2, 3):
            e = ends.get(k)
            direct = ctx.dur(f, e, "Q") if e else None
            hi_cum, lo_cum = (h1, q1) if k == 2 else (m9, h1)
            if direct:
                rows = [direct]
            elif hi_cum and lo_cum:
                v, rows = hi_cum.val - lo_cum.val, [hi_cum, lo_cum]
        else:
            e = fy_end
            direct = ctx.dur(f, e, "Q") if e else None
            if direct:
                rows = [direct]
            elif fy and m9:
                v, rows = fy.val - m9.val, [fy, m9]
            elif fy and q1 and h1 and m9 is None:  # M9 missing: FY - (Q1+Q2+Q3)
                q3 = ctx.dur(f, ends.get(3), "Q") if ends.get(3) else None
                if q3:
                    v, rows = fy.val - q1.val - (h1.val - q1.val) - q3.val, [fy, q1, h1, q3]
        if f == "diluted_shares" and k == 4 and fy:
            # weighted averages are not subtractable and Q1-Q3 may be on another split basis: use the FY average (spec 3.7, simplified)
            v, rows, shares_approx = fy.val, [fy], True
        if v is None and len(rows) == 1:
            v = rows[0].val
        if len(rows) > 1 or k == 4 and rows:
            derived = derived or len(rows) > 1
        if rows and f != "gross_reported":
            filed += [r.filed for r in rows]
            first += [r.first for r in rows]
        vals[f] = v
        if rows and v is not None:
            used[f] = rows
        if f == "diluted_shares" and rows:
            sh_filed = max(r.filed for r in rows)
    vals["_shares_filed"] = sh_filed
    vals["_rows"] = used  # type: ignore[assignment]  # popped by build_quarterly for provenance
    return vals, (max(filed) if filed else None), (max(first) if first else None), derived, shares_approx


def _derived_ebit(vals: dict) -> tuple[float | None, dict[str, float]]:
    """pretax + interest expense, less non-operating items whose tag exists. Returns (ebit, {adj_field: amount removed})."""
    if vals.get("pretax_income") is None or vals.get("interest_expense") is None:
        return None, {}
    removed = {k: vals[k] for k in ADJ if vals.get(k)}
    return vals["pretax_income"] + vals["interest_expense"] - sum(removed.values()), removed


def _mk(vals: dict, bs: BalanceSheet) -> tuple[IncomeStmt, CashFlow]:
    rev, cogs = vals.get("revenue"), vals.get("cogs")
    ebit = vals.get("ebit")
    if ebit is None:
        ebit = _derived_ebit(vals)[0]
    da = vals.get("da")
    if da is None and vals.get("da_dep") is not None:  # no combined D&A tag: depreciation + intangible amortization
        da = vals["da_dep"] + (vals.get("da_intang") or 0.0)
    inc = IncomeStmt(revenue=rev, cogs=cogs, gross_profit=(rev - cogs) if rev is not None and cogs is not None else None,
                     ebit=ebit, da=da, sbc=vals.get("sbc"), interest_expense=vals.get("interest_expense"),
                     pretax_income=vals.get("pretax_income"), income_tax=vals.get("income_tax"),
                     net_income=vals.get("net_income"), diluted_shares=vals.get("diluted_shares"), sga=vals.get("sga"))
    cfo, capex = vals.get("cfo"), vals.get("capex")
    cf = CashFlow(cfo=cfo, capex=capex, fcf=(cfo - capex) if cfo is not None and capex is not None else None)
    return inc, cf


def build_annual(ctx: _Ctx, fys) -> list[PeriodData]:
    out = []
    for s, e in fys:
        vals, filed, first, sh_filed = {}, [], [], None
        rows: dict[str, list[Row]] = {}
        for f in FLOW:
            r = ctx.dur(f, e, "FY", s)
            vals[f] = r.val if r else None
            if r:
                rows[f] = [r]
            if f == "diluted_shares" and r:
                sh_filed = r.filed
            if r and f != "gross_reported":
                filed.append(r.filed); first.append(r.first)
        if not filed:
            continue
        inc, cf = _mk(vals, None)
        bal, bsrc = ctx.balance_with_sources(e)
        out.append(PeriodData(period=Period(start=s, end=e, kind="FY", fiscal_year=_fiscal_label(e), filed=max(filed),
                                            first_filed=ctx.first_known(e) or max(first), shares_filed=sh_filed), income=inc, balance=bal, cashflow=cf,
                              sources={**_flow_sources(rows, inc, cf), **bsrc}))
    return out  # every year; the caller keeps the last 10 as `annual` and the rest only as long_history


def build_quarterly(ctx: _Ctx, fys) -> list[PeriodData]:
    out: list[PeriodData] = []
    years = list(fys[-11:])  # ~40 quarters (10y of history for multiples; spec said 20)
    if years:  # open fiscal year after the last reported FY
        years.append((years[-1][1] + timedelta(days=1), None))
    for s, e in years:
        ends = _quarter_ends(ctx, s)
        if e:
            ends[4] = e
        label = _fiscal_label(e or s + timedelta(days=364))
        for k in (1, 2, 3, 4):
            if k not in ends:
                if e or k == 1:
                    if e:
                        ctx.flags.append(Flag(code=f"quarter_gap:{s}", severity="warn", message=f"Q{k} missing for FY starting {s}"))
                continue
            vals, filed, first, derived, approx = _flow_period(ctx, s, ends, k, e)
            if filed is None:
                if e:
                    ctx.flags.append(Flag(code=f"quarter_gap:{ends[k]}", severity="warn", message=f"no data for Q{k} ending {ends[k]}"))
                continue
            first = ctx.first_known(ends[k]) or first
            rows = vals.pop("_rows")
            inc, cf = _mk(vals, None)
            bal, bsrc = ctx.balance_with_sources(ends[k])
            ps = s if k == 1 else (ends[k - 1] + timedelta(days=1) if k - 1 in ends else None)
            out.append(PeriodData(period=Period(start=ps, end=ends[k], kind="Q", fiscal_year=label, fiscal_quarter=k, filed=filed,
                                                first_filed=first, shares_filed=vals.get("_shares_filed"), derived=derived or k == 4),
                                  income=inc, balance=bal, cashflow=cf, sources={**_flow_sources(rows, inc, cf), **bsrc}))
            if approx:
                ctx.flags.append(Flag(code="q4_shares_approx", period=ends[k], message="Q4 weighted shares approximated"))
    return out[-40:]


SHARE_TAGS = ("WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfSharesOutstandingBasic")


def _nice_ratio(r: float) -> float | None:
    """A stock-split ratio (1.5, 2, 3, 4, 10, ...; reverse splits as 1/n) if r is within 2% of one, else None."""
    if r <= 0:
        return None
    up = r if r >= 1 else 1 / r
    if up < 1.4 or up > 50:  # beyond 50x it is a unit slip (thousands vs units), not a split; _share_unit handles that
        return None
    n = round(up * 2) / 2
    if abs(up - n) / up > 0.02:
        return None
    return n if r >= 1 else 1 / n


def split_events(facts: dict) -> list[tuple[date, float]]:
    """[(boundary, ratio)] inferred from share counts that later filings restated: a period first reported as x and later as
    ~n*x (n a split ratio) marks a split; the boundary is the earliest filing that carries the restated basis. Uses only the
    company's own filings, so it also covers years before the price history starts."""
    gaap = facts.get("facts", {}).get("us-gaap", {})
    seen: list[tuple[date, float]] = []
    for tag in SHARE_TAGS:
        by: dict[tuple, list[tuple[date, float]]] = defaultdict(list)
        for r in gaap.get(tag, {}).get("units", {}).get("shares", []):
            if r.get("form") in FORMS and r.get("start") and r.get("val"):
                by[(r["start"], r["end"])].append((_d(r["filed"]), float(r["val"])))
        for rows in by.values():
            rows.sort()
            for (_, a), (fb, b) in zip(rows, rows[1:]):
                n = _nice_ratio(b / a)
                if n:
                    seen.append((fb, n))
    events: list[tuple[date, float]] = []
    for fb, n in sorted(seen):  # one event per ratio within a year: keep its earliest restating filing
        if not any(m == n and abs((fb - e).days) <= 400 for e, m in events):
            events.append((fb, n))
    return events


def split_adjust(periods: list[PeriodData], events: list[tuple[date, float]], flags: list[Flag]) -> None:
    """Restate each period's diluted shares to the basis of the latest filing (multiplying by every split whose boundary is
    after the filing the count came from) and move shares_filed to that basis, so price-based split logic doesn't apply it twice."""
    for p in periods:
        v, basis = p.income.diluted_shares, p.period.shares_filed or p.period.filed
        if not v or basis is None:
            continue
        later = [(b, n) for b, n in events if b > basis]
        if not later:
            continue
        k = 1.0
        for _, n in later:
            k *= n
        p.income.diluted_shares = v * k
        p.period.shares_filed = max(b for b, _ in later)
        if (fs := p.sources.get("diluted_shares")) is not None:
            p.sources["diluted_shares"] = fs.model_copy(update={"derived": True, "note": f"restated x{k:g} for later stock splits"})
        flags.append(Flag(code="split_adjusted", field="diluted_shares", period=p.period.end,
                          message=f"diluted shares x{k:g} for splits filed after {basis}"))


def _share_unit(v: float, cover: float | None) -> float:
    """1, 1e3 or 1e6: the scale that brings a reported share count within 3x of the cover-page count (1 if no cover count or already close)."""
    if not cover or cover < 1e6 or cover / 3 <= v <= cover * 3:
        return 1.0
    for k in (1e3, 1e6):
        if cover / 3 <= v * k <= cover * 3:
            return k
    return 1.0


def sector_model(sic: int | None) -> str:
    if sic == 6798 or (sic is not None and 6300 <= sic <= 6399):  # REITs; insurers (63xx: out of scope for RI, spec phase-5)
        return "unsupported"
    if sic is not None and 6280 <= sic <= 6289:  # investment advice / asset managers (KKR, ...): fee businesses, not balance-sheet ones
        return "fcff"
    if sic is not None and (6000 <= sic <= 6399 or 6700 <= sic <= 6799):  # banks, SOFI/COF (6199/6141), SCHW is 6211 (brokers) below
        return "residual_income"
    if sic is not None and 6200 <= sic <= 6299:
        return "residual_income"
    return "fcff"


def unsupported_reason(sic: int | None) -> str:
    return ("Insurer (SIC 63xx): residual-income model for insurers is not built" if sic is not None and 6300 <= sic <= 6399
            else "REIT (FFO-based model not built)")


def _ri_period(ctx: _Ctx, label: str, fy: int | None, end: date, bal_end: date, get) -> FinPeriod:
    """One FinPeriod. `get(field)` returns the flow value (FY, or TTM built from YTD rows); balance items come from `bal_end`."""
    inst = lambda n: (r.val if (r := ctx.inst(n, bal_end)) else None)  # noqa: E731
    eq = ctx.balance(bal_end).equity  # StockholdersEquity (parent only, so NCI is already out)
    pref = inst("preferred")
    common = None if eq is None else eq - (pref or 0.0)
    gw, ia = inst("goodwill"), inst("intangibles")
    tang = None if common is None or (gw is None and ia is None) else common - (gw or 0.0) - (ia or 0.0)
    ni = get("ni_common")
    if ni is None and (n := get("net_income")) is not None:
        ni = n - (get("pref_div") or 0.0)
    return FinPeriod(label=label, fiscal_year=fy, equity_common=common, tangible_equity=tang, net_income_common=ni,
                     diluted_shares=get("diluted_shares"), buybacks=get("buybacks"), dividends_common=get("dividends"),
                     nii=get("nii"), provision=get("provision"), deposits=inst("deposits"), loans=inst("loans"))


def build_financials(ctx: _Ctx, fys, annual: list[PeriodData]) -> Financials:
    keep = {p.period.end for p in annual}
    out = []
    for s, e in fys:
        if e in keep:
            get = lambda f, s=s, e=e: (r.val if (r := ctx.dur(f, e, "FY", s)) else None)  # noqa: E731
            out.append(_ri_period(ctx, f"FY{_fiscal_label(e)}", _fiscal_label(e), e, e, get))
    ttm = None
    if fys:  # TTM = last FY + current YTD - prior-year YTD (cash-flow items are YTD only in 10-Qs)
        s_last, e_last = fys[-1]
        s_open = e_last + timedelta(days=1)
        cur_ends, prev_ends = _quarter_ends(ctx, s_open), _quarter_ends(ctx, s_last)
        for k, cls in ((3, "M9"), (2, "H1"), (1, "Q")):
            if k in cur_ends and k in prev_ends and ctx.dur("net_income", cur_ends[k], cls, s_open):
                ce, pe = cur_ends[k], prev_ends[k]

                def get(f, k=k, cls=cls, ce=ce, pe=pe):
                    fy_, cur, prev = ctx.dur(f, e_last, "FY", s_last), ctx.dur(f, ce, cls, s_open), ctx.dur(f, pe, cls, s_last)
                    if f == "diluted_shares":
                        return cur.val if cur else (fy_.val if fy_ else None)  # weighted average: YTD figure, not additive
                    return fy_.val + cur.val - prev.val if fy_ and cur and prev else None
                ttm = _ri_period(ctx, "TTM", None, ce, ce, get)
                break
    return Financials(annual=out, ttm=ttm)


def current_shares(facts: dict) -> tuple[float | None, date | None, bool]:
    rows = [r for r in facts.get("facts", {}).get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", [])
            if r.get("form") in FORMS]
    if not rows:
        return None, None, False
    end = max(r["end"] for r in rows)
    latest = [r for r in rows if r["end"] == end]
    filed = max(r["filed"] for r in latest)
    latest = [r for r in latest if r["filed"] == filed]
    vals = {(r["accn"], r["val"]) for r in latest}  # ponytail: equal-valued classes in one filing would collapse
    return float(sum(v for _, v in vals)), _d(end), len(vals) > 1


def normalize(facts: dict, *, ticker: str, cik: int, sic: int | None = None, name: str = "",
              today: date | None = None) -> Fundamentals:
    if "us-gaap" not in facts.get("facts", {}):
        raise NoFinancials(f"{ticker}: no us-gaap facts (foreign filer?)")
    today = today or date.today()
    ctx = _Ctx(facts, DEBT_SECURITIES_OUTSIDE_CASH.get(ticker.upper()))
    flags = ctx.flags
    sm = sector_model(sic)
    if "Assets" not in ctx.idx and not any(t in ctx.idx for t in DUR["revenue"]):
        flags.append(Flag(code="cik_no_financials", severity="critical", message="CIK has no Assets/Revenue facts"))
    fys = _fy_list(ctx)
    annual_all = build_annual(ctx, fys)
    annual = annual_all[-10:]
    long_history = [AnnualFigure(fiscal_year=p.period.fiscal_year, revenue=p.income.revenue, ebit=p.income.ebit) for p in annual_all]
    quarterly = build_quarterly(ctx, fys)
    split_adjust(annual + quarterly, split_events(facts), flags)
    carry_forward_debt(annual, quarterly, flags)
    ttm = build_ttm(quarterly)
    if ttm is not None and annual:  # some filers only report these in the 10-K (CSCO D&A): use the latest FY value for the TTM
        for fld in ("da", "sbc", "interest_expense"):
            if getattr(ttm.income, fld) is None and getattr(annual[-1].income, fld) is not None:
                setattr(ttm.income, fld, getattr(annual[-1].income, fld))
                flags.append(Flag(code=f"ttm_{fld}_from_fy", severity="warn", field=fld, message=f"quarterly {fld} not reported; TTM uses latest FY value"))
    if ttm is None and annual:
        flags.append(Flag(code="ttm_unavailable", severity="warn", message="fewer than 4 consecutive quarters"))
    shares, shares_date, multi = current_shares(facts)
    if multi:
        flags.append(Flag(code="multi_class_shares", message="summed multiple share classes"))
    if sm != "fcff":
        flags.append(Flag(code="sector_unsupported", severity="critical", message=f"{sm}: FCFF DCF not applicable"))

    latest_fy = annual[-1] if annual else None
    if latest_fy:
        e, s = latest_fy.period.end, latest_fy.period.start
        ctx.balance(e, record=True)
        for f in DUR:
            if f in RI_FIELDS or f in ADJ or f in DA_PARTS or f == "antidilutive":
                continue
            r = ctx.dur(f, e, "FY", s)
            if r:
                ctx.tags_used[f] = r.tag
                if r.tag != DUR[f][0] and f != "gross_reported":
                    flags.append(Flag(code="tag_fallback", field=f, message=f"{f}:{r.tag}", period=e))
        inc = latest_fy.income
        if ctx.dur("ebit", e, "FY", s) is None and inc.ebit is not None:
            removed = _derived_ebit({f: (ctx.dur(f, e, "FY", s) or Row(0, e, e, "", None)).val for f in (*ADJ, "pretax_income", "interest_expense")})[1]
            msg = "pretax + interest" + "".join(f"; removed {k[4:]}={v:g}" for k, v in removed.items())
            flags.append(Flag(code="ebit_derived", severity="warn", field="ebit", message=msg, period=e))
        if "da" not in ctx.tags_used and inc.da is not None:
            dep, intang = ctx.dur("da_dep", e, "FY", s), ctx.dur("da_intang", e, "FY", s)
            if dep:
                ctx.tags_used["da"] = dep.tag + (f" + {intang.tag}" if intang else "")
            if intang:
                flags.append(Flag(code="da_components", severity="info", field="da",
                                  message=f"D&A = {ctx.tags_used['da']} (no combined D&A tag)", period=e))
            else:
                flags.append(Flag(code="da_partial", severity="warn", field="da",
                                  message=f"only {ctx.tags_used.get('da', 'depreciation')} found; intangible amortization missing", period=e))
        if inc.sbc is None:
            flags.append(Flag(code="sbc_missing", severity="warn", field="sbc", period=e))
        if inc.interest_expense is None:
            flags.append(Flag(code="interest_missing", field="interest_expense", period=e))
        bal = latest_fy.balance
        if sm == "fcff" and bal.debt_current is None and bal.debt_noncurrent is None and inc.revenue \
                and (inc.interest_expense or 0) > 0.005 * inc.revenue:
            # interest is being paid on debt that no standard tag reports (Ford puts debt only in its own extension tags,
            # which SEC company facts omit): a silent 0 would overstate equity, so mark the valuation unreliable
            flags.append(Flag(code="debt_missing", severity="critical", field="total_debt", period=e,
                              message=f"interest expense {inc.interest_expense:,.0f} but no standard debt tag; debt treated as 0"))
        if ctx.tags_used.get("diluted_shares") == DUR["diluted_shares"][1]:
            flags.append(Flag(code="shares_basic_fallback", severity="warn", field="diluted_shares", period=e))
        gp = ctx.dur("gross_reported", e, "FY", s)
        if gp and inc.gross_profit and abs(gp.val - inc.gross_profit) > 0.01 * abs(gp.val):
            flags.append(Flag(code="gp_mismatch", field="gross_profit", period=e))
        for p in [latest_fy] + ([ttm] if ttm else []):
            b = p.balance
            if None not in (b.total_assets, b.total_liabilities, b.equity) and \
                    abs(b.total_assets - b.total_liabilities - b.equity - (b.nci or 0)) > 0.01 * abs(b.total_assets):
                flags.append(Flag(code="bs_imbalance", severity="warn", period=p.period.end, message="assets != liabilities + equity"))
        if sm == "fcff":  # critical fields (spec 6)
            need = {"revenue": inc.revenue, "ebit": inc.ebit, "da": inc.da, "capex": latest_fy.cashflow.capex,
                    "cash": latest_fy.balance.cash_and_investments, "total_debt": latest_fy.balance.total_debt,
                    "equity": latest_fy.balance.equity, "shares": inc.diluted_shares or shares}
            for k, v in need.items():
                if v is None:
                    flags.append(Flag(code=f"missing:{k}", severity="critical", field=k, period=e))
    latest_filing = max((p.period.filed for p in annual + quarterly), default=today)
    if (today - latest_filing).days > 140:
        flags.append(Flag(code="stale_filing", severity="warn", message=f"latest filing {latest_filing}"))
    flags[:] = list({(f.code, f.period if f.code != 'q4_shares_approx' else None): f for f in flags}.values())  # one q4_shares_approx is enough
    fin = None
    if sm == "residual_income":
        fin = build_financials(ctx, fys, annual)
        okyrs = [p for p in fin.annual if p.net_income_common is not None and p.equity_common]
        if not fin.annual or fin.annual[-1].net_income_common is None:
            flags.append(Flag(code="ri_no_ni", severity="critical", field="net_income_common", message="no net income to common for the latest FY"))
        if fin.annual and (fin.annual[-1].equity_common or 0) <= 0:
            flags.append(Flag(code="ri_equity_negative", severity="critical", field="equity_common", message="latest common equity missing or <= 0"))
        if len(okyrs) < 3:
            flags.append(Flag(code="ri_few_years", severity="warn", message=f"{len(okyrs)} FY with both ROE inputs (<3)"))
        for p in fin.annual + ([fin.ttm] if fin.ttm else []):
            v = p.diluted_shares
            if v and (k := _share_unit(v, shares)) != 1:
                p.diluted_shares = v * k
    for p in annual + quarterly + ([ttm] if ttm else []):  # filers that report shares "in millions" (e.g. MCD)
        v = p.income.diluted_shares
        if v and (k := _share_unit(v, shares)) != 1:
            p.income.diluted_shares = v * k
            flags.append(Flag(code="shares_unit_rescaled", severity="warn", field="diluted_shares", period=p.period.end,
                              message=f"diluted shares {v:g} look like units of {k:g}; rescaled using the cover-page count"))
    fy_month = latest_fy.period.end.month if latest_fy else None
    anti = ctx.dur("antidilutive", latest_fy.period.end, "FY", latest_fy.period.start) if latest_fy else None
    return Fundamentals(long_history=long_history, antidilutive_excluded=anti.val if anti else None, ticker=ticker.upper(), cik=cik, name=name, fiscal_year_end_month=fy_month, sic=sic, sector_model=sm,
                        annual=annual, quarterly=quarterly, ttm=ttm, financials=fin, shares_outstanding=shares, shares_outstanding_date=shares_date,
                        latest_filing=latest_filing, quality=Quality(flags=flags, tags_used=ctx.tags_used),
                        as_of=datetime.now(timezone.utc))
