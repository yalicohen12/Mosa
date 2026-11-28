"""Offline tests on synthetic companyfacts."""
from datetime import date

import pytest

from app.data.normalize import normalize, sector_model


def fact(tag, rows, unit="USD", ns="us-gaap"):
    return ns, tag, unit, rows


def build(items):
    facts = {"us-gaap": {}, "dei": {}}
    for ns, tag, unit, rows in items:
        facts[ns][tag] = {"units": {unit: rows}}
    return {"facts": facts}


def r(start, end, val, filed, form="10-K"):
    d = {"end": end, "val": val, "filed": filed, "form": form, "accn": f"a-{filed}"}
    if start:
        d["start"] = start
    return d


# FY2024 calendar: Q1 100, Q2 110, Q3 120, FY 460 (=> Q4 130). 2025: Q1 140 only (open year).
REV = [r("2024-01-01", "2024-03-31", 100, "2024-05-01", "10-Q"), r("2024-04-01", "2024-06-30", 110, "2024-08-01", "10-Q"),
       r("2024-01-01", "2024-06-30", 210, "2024-08-01", "10-Q"), r("2024-07-01", "2024-09-30", 120, "2024-11-01", "10-Q"),
       r("2024-01-01", "2024-09-30", 330, "2024-11-01", "10-Q"), r("2024-01-01", "2024-12-31", 460, "2025-02-01"),
       r("2025-01-01", "2025-03-31", 140, "2025-05-01", "10-Q"),
       r("2025-01-01", "2025-03-31", 999, "2025-05-02", "8-K")]  # wrong form: ignored
# Cash flow is YTD only
CFO = [r("2024-01-01", "2024-03-31", 10, "2024-05-01", "10-Q"), r("2024-01-01", "2024-06-30", 25, "2024-08-01", "10-Q"),
       r("2024-01-01", "2024-09-30", 45, "2024-11-01", "10-Q"), r("2024-01-01", "2024-12-31", 70, "2025-02-01"),
       r("2025-01-01", "2025-03-31", 12, "2025-05-01", "10-Q")]
INST = lambda tag, vals: fact(tag, [r(None, e, v, "2025-02-01") for e, v in vals])  # noqa: E731


def mk(extra=()):
    return build([fact("Revenues", REV), fact("NetCashProvidedByUsedInOperatingActivities", CFO),
                  fact("NetIncomeLoss", [r("2024-01-01", "2024-12-31", 50, "2025-02-01")]), *extra])


def test_q4_ytd_diffs_and_form_filter():
    f = normalize(mk(), ticker="T", cik=1, today=date(2025, 6, 1))
    q = {(p.period.fiscal_year, p.period.fiscal_quarter): p for p in f.quarterly}
    assert [q[(2024, k)].income.revenue for k in (1, 2, 3, 4)] == [100, 110, 120, 130]
    assert [q[(2024, k)].cashflow.cfo for k in (1, 2, 3, 4)] == [10, 15, 20, 25]  # from YTD diffs
    assert q[(2024, 4)].period.derived and not q[(2024, 1)].period.derived
    assert f.annual[-1].income.revenue == 460 and q[(2025, 1)].income.revenue == 140  # 8-K 999 ignored


def test_ttm_and_gap():
    f = normalize(mk(), ticker="T", cik=1, today=date(2025, 6, 1))
    assert f.ttm.income.revenue == 110 + 120 + 130 + 140 and f.ttm.cashflow.cfo == 15 + 20 + 25 + 12
    assert f.ttm.period.end == date(2025, 3, 31)
    g = normalize(build([fact("Revenues", REV[:3])]), ticker="T", cik=1, today=date(2025, 6, 1))
    assert g.ttm is None


def test_latest_filed_wins_and_tag_stitching():
    old = fact("SalesRevenueNet", [r("2023-01-01", "2023-12-31", 400, "2024-02-01")])
    restated = [r("2024-01-01", "2024-12-31", 460, "2025-02-01"), r("2024-01-01", "2024-12-31", 470, "2025-06-01", "10-K/A")]
    f = normalize(build([old, fact("Revenues", restated)]), ticker="T", cik=1, today=date(2025, 7, 1))
    assert [a.income.revenue for a in f.annual] == [400, 470]  # stitched across tags; restatement wins
    assert f.quality.tags_used["revenue"] == "Revenues" and any(x.code == "tag_fallback" for x in f.quality.flags)  # 2nd-choice tag


def test_debt_composites_no_double_count():
    fy = [r("2024-01-01", "2024-12-31", 1, "2025-02-01")]
    items = [fact("NetIncomeLoss", fy), INST("DebtCurrent", [("2024-12-31", 30)]), INST("CommercialPaper", [("2024-12-31", 20)]),
             INST("LongTermDebtNoncurrent", [("2024-12-31", 100)])]
    b = normalize(build(items), ticker="T", cik=1, today=date(2025, 3, 1)).annual[-1].balance
    assert b.debt_current == 30 and b.total_debt == 130  # DebtCurrent used alone
    items2 = [fact("NetIncomeLoss", fy), INST("LongTermDebt", [("2024-12-31", 150)]), INST("LongTermDebtCurrent", [("2024-12-31", 10)]),
              INST("CommercialPaper", [("2024-12-31", 5)])]
    b2 = normalize(build(items2), ticker="T", cik=1, today=date(2025, 3, 1)).annual[-1].balance
    assert b2.debt_current == 15 and b2.debt_noncurrent == 140  # total LTD minus current portion


def test_missing_is_none_and_ebit_derived():
    fy = [r("2024-01-01", "2024-12-31", 1, "2025-02-01")]
    items = [fact("NetIncomeLoss", fy), fact("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
                                            [r("2024-01-01", "2024-12-31", 90, "2025-02-01")]),
             fact("InterestExpense", [r("2024-01-01", "2024-12-31", 10, "2025-02-01")])]
    f = normalize(build(items), ticker="T", cik=1, today=date(2025, 3, 1))
    a = f.annual[-1]
    assert a.income.ebit == 100 and a.income.sbc is None and a.balance.cash is None
    codes = {x.code for x in f.quality.flags}
    assert {"ebit_derived", "sbc_missing"} <= codes


def test_52_53_week_year_and_label():
    # Retail year ending 2026-01-31 is labelled FY2025
    fy = [r("2025-02-01", "2026-01-31", 5, "2026-03-20")]
    f = normalize(build([fact("NetIncomeLoss", fy)]), ticker="T", cik=1, today=date(2026, 4, 1))
    assert f.annual[-1].period.fiscal_year == 2025 and f.fiscal_year_end_month == 1


def test_sector_routing_and_dei_shares():
    assert sector_model(6021) == "residual_income" and sector_model(6798) == "unsupported" and sector_model(3571) == "fcff"
    facts = mk()
    facts["facts"]["dei"]["EntityCommonStockSharesOutstanding"] = {"units": {"shares": [
        {"end": "2025-04-20", "val": 600, "accn": "x", "filed": "2025-05-01", "form": "10-Q"},
        {"end": "2025-04-20", "val": 400, "accn": "x", "filed": "2025-05-01", "form": "10-Q"}]}}
    f = normalize(facts, ticker="T", cik=1, today=date(2025, 6, 1))
    assert f.shares_outstanding == 1000 and any(x.code == "multi_class_shares" for x in f.quality.flags)


def test_ttm_falls_back_to_fy_for_annual_only_fields():
    da = fact("DepreciationDepletionAndAmortization", [r("2024-01-01", "2024-12-31", 40, "2025-02-01")])  # 10-K only, no 10-Q rows
    f = normalize(mk([da]), ticker="T", cik=1, today=date(2025, 6, 1))
    assert f.ttm.income.da == 40 and any(x.code == "ttm_da_from_fy" for x in f.quality.flags)


def test_share_unit_rescale():
    from app.data.normalize import _share_unit
    assert _share_unit(716.4, 705_784_744) == 1e6      # reported in millions
    assert _share_unit(715_000, 705_784_744) == 1e3    # reported in thousands
    assert _share_unit(7.0e8, 7.05e8) == 1.0           # already right
    assert _share_unit(5e8, 1.2e9) == 1.0              # within 3x: a real buyback/split difference, not a unit error
    assert _share_unit(716.4, None) == 1.0


def _fy(tag, v):
    return fact(tag, [r("2024-01-01", "2024-12-31", v, "2025-02-01")])


def _cop_like(extra=(), ebit=None):
    base = [fact("Revenues", [r("2024-01-01", "2024-12-31", 1000, "2025-02-01")]), _fy("NetIncomeLoss", 150),
            _fy("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", 250),
            _fy("InterestExpense", 20), *extra]
    return normalize(build(base + ([_fy("OperatingIncomeLoss", ebit)] if ebit else [])), ticker="T", cik=1, today=date(2025, 6, 1))


def test_derived_ebit_strips_nonoperating_items():
    f = _cop_like([_fy("IncomeLossFromEquityMethodInvestments", 30), _fy("GainLossOnSaleOfPropertyPlantEquipment", 10),
                   _fy("InvestmentIncomeInterest", 5)])
    assert f.annual[-1].income.ebit == 250 + 20 - 30 - 10 - 5
    flag = next(x for x in f.quality.flags if x.code == "ebit_derived")
    assert all(k in flag.message for k in ("equity_income=30", "gain_ppe=10", "invest_income=5"))


def test_derived_ebit_signs_and_missing_tags():
    # losses are added back; absent tags change nothing
    f = _cop_like([_fy("IncomeLossFromEquityMethodInvestments", -8), _fy("GainLossOnSaleOfBusiness", -4)])
    assert f.annual[-1].income.ebit == 270 + 8 + 4
    assert _cop_like().annual[-1].income.ebit == 270


def test_reported_ebit_untouched():
    f = _cop_like([_fy("IncomeLossFromEquityMethodInvestments", 30)], ebit=222)
    assert f.annual[-1].income.ebit == 222 and not any(x.code == "ebit_derived" for x in f.quality.flags)

def test_sector_routing_insurers_and_asset_managers():
    assert sector_model(6324) == "unsupported" and sector_model(6331) == "unsupported"
    assert sector_model(6282) == "fcff"
    assert all(sector_model(s) == "residual_income" for s in (6021, 6199, 6141, 6211))


def test_da_from_components_when_no_combined_tag():
    # MSFT/AVGO/ORCL style: Depreciation and AmortizationOfIntangibleAssets as separate lines -> summed
    f = normalize(mk([_fy("Depreciation", 30), _fy("AmortizationOfIntangibleAssets", 5)]), ticker="T", cik=1, today=date(2025, 6, 1))
    assert f.annual[-1].income.da == 35
    assert any(x.code == "da_components" for x in f.quality.flags) and not any(x.code == "da_partial" for x in f.quality.flags)


def test_da_components_take_larger_depreciation_line_not_sum():
    # AMD style: OtherDepreciationAndAmortization (0.75) already includes Depreciation (0.52); adding both would double count
    f = normalize(mk([_fy("Depreciation", 52), _fy("OtherDepreciationAndAmortization", 75), _fy("AmortizationOfIntangibleAssets", 230)]),
                  ticker="T", cik=1, today=date(2025, 6, 1))
    assert f.annual[-1].income.da == 305


def test_combined_da_tag_wins_and_depreciation_alone_is_partial():
    f = normalize(mk([_fy("DepreciationDepletionAndAmortization", 40), _fy("Depreciation", 30), _fy("AmortizationOfIntangibleAssets", 5)]),
                  ticker="T", cik=1, today=date(2025, 6, 1))
    assert f.annual[-1].income.da == 40 and not any(x.code.startswith("da_") for x in f.quality.flags)
    g = normalize(mk([_fy("Depreciation", 30)]), ticker="T", cik=1, today=date(2025, 6, 1))
    assert g.annual[-1].income.da == 30 and any(x.code == "da_partial" for x in g.quality.flags)


def test_bridge_balance_items():
    bal = [INST("PreferredStockValue", [("2024-12-31", 300)]), INST("EquityMethodInvestments", [("2024-12-31", 400)]),
           INST("DefinedBenefitPensionPlanLiabilitiesNoncurrent", [("2024-12-31", 900)]),
           INST("OtherPostretirementDefinedBenefitPlanLiabilitiesNoncurrent", [("2024-12-31", 300)]),
           INST("DefinedBenefitPlanAssetsForPlanBenefitsNoncurrent", [("2024-12-31", 200)])]
    f = normalize(mk(bal), ticker="T", cik=1, today=date(2025, 6, 1))
    b = f.annual[-1].balance
    assert (b.preferred, b.equity_investments, b.pension_net_liability) == (300, 400, 1000)  # 900 + 300 - 200
    from app.engine.inputs import base_from_fundamentals
    base = base_from_fundamentals(f.model_copy(update={"shares_outstanding": 1e6}), 10.0)
    assert base.preferred == 300 / 1e6 and base.equity_investments == 400 / 1e6 and base.pension_deficit == 1000 / 1e6


HOLDINGS = [INST("EquityMethodInvestments", [("2024-12-31", 400)]),
            INST("EquitySecuritiesWithoutReadilyDeterminableFairValueAmount", [("2024-12-31", 1000)]),
            INST("AvailableForSaleSecuritiesDebtSecurities", [("2024-12-31", 2000)])]


@pytest.mark.parametrize("ticker,other", [("T", 1000), ("AMZN", 3000), ("amzn", 3000)])
def test_other_investments_added_after_tax(ticker, other, monkeypatch):
    from app.data.overrides import DEBT_SECURITIES_OUTSIDE_CASH
    from app.engine.inputs import base_from_fundamentals
    monkeypatch.setitem(DEBT_SECURITIES_OUTSIDE_CASH, "AMZN", date(2024, 12, 31))  # the synthetic facts are dated 2024
    f = normalize(mk(HOLDINGS), ticker=ticker, cik=1, today=date(2025, 6, 1))
    assert f.annual[-1].balance.other_investments == other
    assert f.annual[-1].balance.equity_investments == 400
    base = base_from_fundamentals(f.model_copy(update={"shares_outstanding": 1e6}), 10.0)
    assert base.equity_investments == pytest.approx((400 + 0.79 * other) / 1e6)


def test_listed_debt_securities_ignored_before_the_checked_date():
    """AMZN's 2017-18 filings use the same tag for securities already inside cash and short-term investments."""
    old = [INST("AvailableForSaleSecuritiesDebtSecurities", [("2017-12-31", 2000), ("2025-12-31", 3000)]),
           INST("EquityMethodInvestments", [("2017-12-31", 400), ("2025-12-31", 400)])]
    from app.data.normalize import _Ctx
    from app.data.overrides import DEBT_SECURITIES_OUTSIDE_CASH
    ctx = _Ctx(mk(old), DEBT_SECURITIES_OUTSIDE_CASH["AMZN"])
    assert ctx.balance(date(2017, 12, 31)).other_investments is None
    assert ctx.balance(date(2025, 12, 31)).other_investments == 3000


def test_other_investments_absent_or_equity_only():
    f = normalize(mk(), ticker="AMZN", cik=1, today=date(2025, 6, 1))
    assert f.annual[-1].balance.other_investments is None
    g = normalize(mk(HOLDINGS[:2]), ticker="AMZN", cik=1, today=date(2025, 6, 1))
    assert g.annual[-1].balance.other_investments == 1000


def test_pension_liability_tag_precedence():
    combined = [INST("PensionAndOtherPostretirementDefinedBenefitPlansLiabilitiesNoncurrent", [("2024-12-31", 700)]),
                INST("DefinedBenefitPensionPlanLiabilitiesNoncurrent", [("2024-12-31", 500)])]  # component of the combined line
    assert normalize(mk(combined), ticker="T", cik=1, today=date(2025, 6, 1)).annual[-1].balance.pension_net_liability == 700
    funded_only = [INST("DefinedBenefitPlanFundedStatusOfPlan", [("2024-12-31", -250)])]
    assert normalize(mk(funded_only), ticker="T", cik=1, today=date(2025, 6, 1)).annual[-1].balance.pension_net_liability == 250
    assert normalize(mk(), ticker="T", cik=1, today=date(2025, 6, 1)).annual[-1].balance.pension_net_liability is None


def test_antidilutive_securities_warning():
    # loss-makers report diluted = basic; the excluded awards are surfaced so per-share value is not silently overstated
    from app.engine.inputs import base_from_fundamentals
    anti = fact("AntidilutiveSecuritiesExcludedFromComputationOfEarningsPerShareAmount",
                [r("2024-01-01", "2024-12-31", 20e6, "2025-02-01")], unit="shares")
    shares = fact("WeightedAverageNumberOfDilutedSharesOutstanding", [r("2024-01-01", "2024-12-31", 100e6, "2025-02-01")], unit="shares")
    f = normalize(mk([anti, shares]), ticker="T", cik=1, today=date(2025, 6, 1))
    assert f.antidilutive_excluded == 20e6
    w = [x for x in base_from_fundamentals(f.model_copy(update={"shares_outstanding": 100e6}), 10.0).warnings if "anti-dilutive" in x]
    assert w and "20%" in w[0] and "17%" in w[0]  # 20M on 100M shares -> value up to 1 - 1/1.2 = 17% lower
    small = normalize(mk([shares, fact(anti[1], [r("2024-01-01", "2024-12-31", 1e6, "2025-02-01")], unit="shares")]),
                      ticker="T", cik=1, today=date(2025, 6, 1))
    assert not [x for x in base_from_fundamentals(small.model_copy(update={"shares_outstanding": 100e6}), 10.0).warnings if "anti-dilutive" in x]


def _sh(rows):
    return fact("WeightedAverageNumberOfDilutedSharesOutstanding", rows, unit="shares")


def test_split_inferred_from_restated_comparatives_and_applied_to_older_years():
    # FY2023 first filed as 100 (2024-02), restated as 400 in the 2025 10-K after a 4:1 split; FY2022 only ever filed pre-split
    shares = _sh([r("2022-01-01", "2022-12-31", 98, "2023-02-01"), r("2023-01-01", "2023-12-31", 100, "2024-02-01"),
                  r("2023-01-01", "2023-12-31", 400, "2025-02-01"), r("2024-01-01", "2024-12-31", 410, "2025-02-01")])
    rev = fact("Revenues", [r(f"{y}-01-01", f"{y}-12-31", 1000, f"{y + 1}-02-01") for y in (2022, 2023, 2024)])
    f = normalize(build([rev, shares]), ticker="T", cik=1, today=date(2025, 6, 1))
    by = {p.period.fiscal_year: p for p in f.annual}
    assert by[2022].income.diluted_shares == 392 and by[2023].income.diluted_shares == 400 and by[2024].income.diluted_shares == 410
    assert by[2022].period.shares_filed == date(2025, 2, 1)  # moved to the restated basis: price-split logic must not reapply it
    assert any(x.code == "split_adjusted" and x.period == date(2022, 12, 31) for x in f.quality.flags)


def test_split_ratio_detection():
    from app.data.normalize import _nice_ratio
    assert _nice_ratio(4.0002) == 4 and _nice_ratio(10.0) == 10 and _nice_ratio(1.5) == 1.5 and _nice_ratio(0.1) == 0.1
    assert _nice_ratio(1.0015) is None and _nice_ratio(1.2) is None and _nice_ratio(3.3) is None and _nice_ratio(1000.0) is None


def test_debt_missing_flagged_when_interest_paid_without_debt_tags():
    base = [_fy("InterestExpense", 50)]  # 50 / 1000 revenue: clearly borrowing
    f = _cop_like(base, ebit=200)
    assert any(x.code == "debt_missing" and x.severity == "critical" for x in f.quality.flags)
    g = _cop_like(base + [fact("LongTermDebtNoncurrent", [r(None, "2024-12-31", 900, "2025-02-01")])], ebit=200)
    assert not any(x.code == "debt_missing" for x in g.quality.flags)


def test_long_term_notes_payable_and_combined_debt_fallbacks():
    inst = lambda tag, v: fact(tag, [r(None, "2024-12-31", v, "2025-02-01")])  # noqa: E731
    f = _cop_like([inst("DebtCurrent", 72), inst("LongTermNotesPayable", 1223)], ebit=200)  # ORCL style
    assert f.annual[-1].balance.total_debt == 1295 and not any(x.code == "debt_missing" for x in f.quality.flags)
    g = _cop_like([inst("DebtCurrent", 72), inst("DebtLongtermAndShorttermCombinedAmount", 1295)], ebit=200)
    assert g.annual[-1].balance.debt_noncurrent == 1223
    h = _cop_like([inst("LongTermDebtNoncurrent", 500), inst("LongTermNotesPayable", 200)], ebit=200)  # component: not added
    assert h.annual[-1].balance.debt_noncurrent == 500


def test_revenue_last_resort_tags_per_period():
    # PFE 2014: total revenue only as SalesRevenueGoodsNet; later years use the standard tag, which wins where present
    goods = fact("SalesRevenueGoodsNet", [r("2023-01-01", "2023-12-31", 900, "2024-02-01"), r("2024-01-01", "2024-12-31", 990, "2025-02-01")])
    std = fact("RevenueFromContractWithCustomerExcludingAssessedTax", [r("2024-01-01", "2024-12-31", 1000, "2025-02-01")])
    ni = fact("NetIncomeLoss", [r("2023-01-01", "2023-12-31", 50, "2024-02-01"), r("2024-01-01", "2024-12-31", 60, "2025-02-01")])
    f = normalize(build([goods, std, ni]), ticker="T", cik=1, today=date(2025, 6, 1))
    assert {p.period.fiscal_year: p.income.revenue for p in f.annual} == {2023: 900, 2024: 1000}


def test_base_inputs_fall_back_to_annual_revenue_when_quarters_untagged():
    # XOM 2014-16: the 10-K tags revenue, the 10-Qs don't, so TTM revenue is None while the FY has it
    from app.engine.inputs import base_from_fundamentals
    f = normalize(mk([_sh([r("2024-01-01", "2024-12-31", 100e6, "2025-02-01")])]), ticker="T", cik=1, today=date(2025, 6, 1))
    income = f.ttm.income.model_copy(update={"revenue": None})
    f = f.model_copy(update={"shares_outstanding": 100e6, "ttm": f.ttm.model_copy(update={"income": income})})
    base = base_from_fundamentals(f, 10.0)
    assert base.revenue_ttm == 460 / 1e6 and any("quarterly revenue not tagged" in w for w in base.warnings)


def test_debt_line_only_in_10k_is_carried_into_later_quarters():
    # ORCL: long-term notes tagged in the 10-K but not in the next 10-Q -> the quarter (and the valuation) must keep them
    q = r(None, "2025-03-31", 0, "2025-05-01", "10-Q")
    items = [
        INST("LongTermNotesPayable", [("2024-12-31", 1000)]),
        INST("DebtCurrent", [("2024-12-31", 50)]),
        fact("NotesPayableCurrent", [r(None, "2025-03-31", 60, "2025-05-01", "10-Q")]),
        fact("Assets", [r(None, "2024-12-31", 5000, "2025-02-01"), {**q, "val": 5100}]),
    ]
    f = normalize(mk(items), ticker="T", cik=1, today=date(2025, 6, 1))
    lq = f.quarterly[-1]
    assert lq.period.end == date(2025, 3, 31)
    assert lq.balance.debt_noncurrent == 1000 and lq.balance.debt_current == 60  # carried, and current notes read
    assert f.ttm.balance.total_debt == 1060
    assert any(x.code == "debt_carried_forward" and x.field == "debt_noncurrent" for x in f.quality.flags)


def test_old_debt_is_not_carried_past_a_year():
    from app.data.normalize import carry_forward_debt
    from app.data.models import BalanceSheet, CashFlow, IncomeStmt, Period, PeriodData

    def pd(end, kind, debt):
        return PeriodData(period=Period(start=end, end=end, kind=kind, fiscal_year=end.year, filed=end, first_filed=end),
                          income=IncomeStmt(), balance=BalanceSheet(debt_noncurrent=debt), cashflow=CashFlow())
    a = [pd(date(2023, 12, 31), "FY", 1000)]
    q = [pd(date(2025, 3, 31), "Q", None)]
    flags = []
    carry_forward_debt(a, q, flags)
    assert q[0].balance.debt_noncurrent is None and not flags


def test_statement_values_carry_their_filing_source():
    # #107: every statement value names the XBRL fact and accession it came from; computed ones are marked derived
    f = normalize(mk([INST("Assets", [("2024-12-31", 5000)])]), ticker="T", cik=1, today=date(2025, 6, 1))
    fy = f.annual[-1]
    rev = fy.sources["revenue"]
    assert (rev.tag, rev.accn, rev.form, rev.filed, rev.derived) == ("Revenues", "a-2025-02-01", "10-K", date(2025, 2, 1), False)
    assert fy.sources["total_assets"].accn == "a-2025-02-01"
    q4 = next(p for p in f.quarterly if p.period.end == date(2024, 12, 31))
    assert q4.sources["revenue"].derived and q4.sources["revenue"].note  # Q4 = FY - 9M
    q1 = f.quarterly[0]
    assert q1.sources["revenue"].accn == "a-2024-05-01" and not q1.sources["revenue"].derived
    assert "cfo" in fy.sources and "gross_profit" not in fy.sources  # computed lines have no single filing


def test_carried_debt_source_points_at_the_original_filing():
    q = r(None, "2025-03-31", 0, "2025-05-01", "10-Q")
    items = [INST("LongTermNotesPayable", [("2024-12-31", 1000)]),
             fact("Assets", [r(None, "2024-12-31", 5000, "2025-02-01"), {**q, "val": 5100}])]
    f = normalize(mk(items), ticker="T", cik=1, today=date(2025, 6, 1))
    src = f.quarterly[-1].sources["debt_noncurrent"]
    assert src.accn == "a-2025-02-01" and src.derived and "carried" in (src.note or "")


def test_fallback_tag_is_marked_in_the_source():
    # #107: a value read from a later tag in the fallback list says so; the preferred concept does not
    prim = normalize(mk([INST("CashAndCashEquivalentsAtCarryingValue", [("2024-12-31", 10)])]), ticker="T", cik=1, today=date(2025, 6, 1))
    fb = normalize(mk([INST("CashAndDueFromBanks", [("2024-12-31", 10)])]), ticker="T", cik=1, today=date(2025, 6, 1))
    assert not prim.annual[-1].sources["cash"].fallback
    assert fb.annual[-1].sources["cash"].fallback and fb.annual[-1].sources["cash"].tag == "CashAndDueFromBanks"
    assert fb.annual[-1].sources["revenue"].fallback  # "Revenues" is the second revenue tag, so a filer using it is on the fallback list
