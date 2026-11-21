"""Quality scores (#105): hand-computed golden values, model choice by SIC, and honest handling of missing inputs."""
from datetime import date

import pytest

from app.engine.fundamentals import BalanceSheet, CashFlow, IncomeStmt, Period, PeriodData
from app.engine.quality import altman, beneish, checks, is_manufacturer, piotroski


def pd(year: int, *, rev=1100.0, cogs=660.0, ebit=150.0, ni=100.0, cfo=150.0, capex=50.0, sga=200.0, da=40.0, sbc=10.0,
       shares=100.0, ta=1000.0, tl=600.0, eq=400.0, ca=500.0, cl=300.0, re=400.0, rec=110.0, ppe=300.0, ltd=200.0) -> PeriodData:
    e = date(year, 12, 31)
    return PeriodData(period=Period(start=date(year, 1, 1), end=e, kind="FY", fiscal_year=year, filed=e, first_filed=e),
                      income=IncomeStmt(revenue=rev, cogs=cogs, ebit=ebit, net_income=ni, sga=sga, da=da, sbc=sbc, diluted_shares=shares),
                      balance=BalanceSheet(total_assets=ta, total_liabilities=tl, equity=eq, current_assets=ca, current_liabilities=cl,
                                           retained_earnings=re, receivables=rec, ppe_net=ppe, debt_noncurrent=ltd),
                      cashflow=CashFlow(cfo=cfo, capex=capex, fcf=None if cfo is None or capex is None else cfo - capex))


def test_manufacturer_is_sic_2000_to_3999():
    assert is_manufacturer(3571) and not is_manufacturer(7372) and not is_manufacturer(None)


def test_altman_z_golden_manufacturer():
    # 1.2(0.2) + 1.4(0.4) + 3.3(0.15) + 0.6(1200/600) + 1.0(1.1) = 0.24 + 0.56 + 0.495 + 1.2 + 1.1
    s = altman(pd(2025), market_cap=1200.0, sic=3571)
    assert s.variant.startswith("Z ") and s.score == pytest.approx(3.595) and s.zone == "safe"
    assert [c.key for c in s.components] == ["x1", "x2", "x3", "x4", "x5"]


def test_altman_z2_golden_non_manufacturer_and_distress():
    # 6.56(0.2) + 3.26(0.4) + 6.72(0.15) + 1.05(400/600)
    s = altman(pd(2025), market_cap=1200.0, sic=7372)
    assert s.variant.startswith("Z''") and s.score == pytest.approx(1.312 + 1.304 + 1.008 + 0.7) and s.zone == "safe"
    bad = altman(pd(2025, ca=200, cl=400, re=-300, ebit=-20, eq=-100, tl=1100), market_cap=50.0, sic=7372)
    assert bad.score is not None and bad.score < 1.10 and bad.zone == "distress"


def test_altman_missing_input_gives_no_score_not_zero():
    s = altman(pd(2025, re=None), market_cap=1200.0, sic=3571)
    assert s.score is None and s.zone is None and "retained_earnings" in s.missing


def test_beneish_neutral_profile_is_minus_2_48():
    # every index 1 and no accruals: -4.84 + 0.920 + 0.528 + 0.404 + 0.892 + 0.115 - 0.172 - 0.327 = -2.48
    s = beneish(pd(2025, ni=150.0, cfo=150.0), pd(2024, ni=150.0, cfo=150.0))
    assert s.score == pytest.approx(-2.48) and s.zone == "unlikely_manipulator" and not s.missing


def test_beneish_accruals_and_receivables_push_toward_manipulator():
    # receivables doubled vs sales (DSRI 2), accruals 15% of assets: -2.48 + 0.92 + 4.679 * 0.15
    s = beneish(pd(2025, rec=220.0, ni=300.0, cfo=150.0), pd(2024))
    assert s.score == pytest.approx(-2.48 + 0.92 + 4.679 * 0.15) and s.zone == "likely_manipulator"


def test_beneish_missing_index_is_neutral_and_flagged():
    s = beneish(pd(2025, sga=None, ni=150.0), pd(2024, sga=None, ni=150.0))
    sgai = next(c for c in s.components if c.key == "sgai")
    assert sgai.imputed and sgai.value == 1.0 and "sga" in s.missing and "1 of 8" in s.note


def test_piotroski_all_nine_for_an_improving_company():
    prev2 = pd(2023)
    prev = pd(2024, ni=60.0, cfo=90.0, cogs=700.0, rev=1000.0, cl=320.0, ltd=250.0, shares=101.0)
    cur = pd(2025, ni=100.0, cfo=150.0, cogs=660.0, rev=1100.0, cl=300.0, ltd=200.0, shares=100.0)
    s = piotroski(cur, prev, prev2)
    assert s.score == 9 and s.out_of == 9 and s.zone == "strong"


def test_piotroski_scores_only_computable_signals():
    s = piotroski(pd(2025, cogs=None), pd(2024, cogs=None), pd(2023))
    assert s.out_of == 8 and "cogs" in s.missing and next(c for c in s.components if c.key == "dmargin").value is None


def test_piotroski_zone_is_rescaled_to_nine_signals():
    weak = piotroski(pd(2025, ni=-50.0, cfo=-10.0, cogs=None, cl=400.0, ltd=300.0, shares=120.0, rev=900.0), pd(2024, cogs=None), pd(2023))
    assert weak.out_of == 8 and weak.score is not None and weak.score <= 2 and weak.zone == "weak"


def test_accrual_checks():
    sloan, conv, sbc = checks(pd(2025, ni=150.0, cfo=100.0), pd(2024))
    assert sloan.value == pytest.approx(50 / 1000) and conv.value == pytest.approx(100 / 150) and sbc.value == pytest.approx(10 / 50)
