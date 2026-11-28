from datetime import date, datetime

import pytest

from app.data.models import BalanceSheet, CashFlow, Fundamentals, IncomeStmt, Period, PeriodData
from app.engine.dcf import value
from app.engine.defaults import BETA_REGRESSION_WEIGHT, MacroInputs, derive_assumptions, scenarios
from app.engine.inputs import base_from_fundamentals

MACRO = MacroInputs(risk_free=0.045, erp=0.05, beta_adjusted=1.1, industry_ev_ebitda=14)


def fy(i, rev, margin, tax_rate=0.2, capex=0.04, da=0.03):
    end = date(2020 + i, 12, 31)
    ebit = rev * margin
    return PeriodData(
        period=Period(start=date(2020 + i, 1, 1), end=end, kind="FY", fiscal_year=2020 + i, filed=date(2021 + i, 2, 1)),
        income=IncomeStmt(revenue=rev, ebit=ebit, da=rev * da, sbc=rev * 0.01, interest_expense=rev * 0.005,
                          pretax_income=ebit, income_tax=max(ebit, 0) * tax_rate, net_income=ebit * (1 - tax_rate), diluted_shares=1e9),
        balance=BalanceSheet(cash=rev * 0.1, debt_current=rev * 0.02, debt_noncurrent=rev * 0.2, equity=rev * 0.5, current_assets=rev * 0.4,
                             current_liabilities=rev * 0.3, operating_leases=rev * 0.02),
        cashflow=CashFlow(cfo=ebit, capex=rev * capex, fcf=ebit - rev * capex))


def company(growth, margin):
    revs = [1e10 * (1 + growth) ** i for i in range(6)]
    annual = [fy(i, r, margin) for i, r in enumerate(revs)]
    qs = []
    for k in range(8):  # quarterly: a year of growth split into 4
        r = revs[-1] / 4 * (1 + growth / 4) ** (k - 3)
        p = fy(5, r, margin)
        end = date(2024, 3, 31 + 0) if False else date(2024 + (k + 2) // 4 - 1, ((k + 2) % 4) * 3 + 3, 28)
        qs.append(PeriodData(period=Period(start=end, end=end, kind="Q", fiscal_year=end.year, fiscal_quarter=1, filed=end), income=p.income, balance=p.balance, cashflow=p.cashflow))
    ttm = fy(5, revs[-1], margin)
    return Fundamentals(ticker="T", cik=1, annual=annual, quarterly=qs, ttm=ttm, shares_outstanding=1e9, latest_filing=date(2026, 1, 1), as_of=datetime(2026, 1, 2))


@pytest.mark.parametrize("name,growth,margin", [("stable", 0.04, 0.22), ("hyper", 0.35, 0.12), ("loss", 0.15, -0.08)])
def test_defaults_are_valid_and_scenarios_ordered(name, growth, margin):
    f = company(growth, margin)
    base = base_from_fundamentals(f, price=50.0)
    a, prov, dq, _ = derive_assumptions(f, MACRO, base)
    assert prov["revenue_growth_y1"] and prov["tax_rate"]
    assert -0.10 <= a.revenue_growth_y1 <= 0.30
    s = scenarios(a)
    vals = [value(base, x, reverse=False).value_per_share for x in (s.bear, s.base, s.bull)]
    assert s.bear.wacc == s.base.wacc == s.bull.wacc  # scenarios move operations, never the market-set discount rate
    assert s.bear.terminal_growth == s.base.terminal_growth == s.bull.terminal_growth
    assert vals[0] < vals[1] < vals[2], (name, vals)  # loss-makers get a placeholder target margin, so ordering holds too
    if margin < 0:
        assert a.ebit_margin_target == 0.10 and a.margin_converge_years == 10 and "PLACEHOLDER" in prov["ebit_margin_target"]


def test_loss_maker_flags_tax_default_and_lease_note():
    f = company(0.15, -0.08)
    a, prov, dq, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 50.0))
    assert a.tax_rate == 0.21 and any(d["field"] == "tax_rate" for d in dq)
    assert any(d["field"] == "ebit_margin" for d in dq)  # lease interest add-back noted


def test_margin_clamp_is_reported_in_provenance():
    f = company(0.10, 0.75)
    a, prov, _, anchors = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert a.ebit_margin_target == 0.60 and "clamped" in prov["ebit_margin_target"]


def test_cyclical_uses_through_cycle_margin_not_peak():
    from app.engine.defaults import is_cyclical
    assert is_cyclical(3674) and is_cyclical(3572) and is_cyclical(1311) and not is_cyclical(3571) and not is_cyclical(2834) and not is_cyclical(None)
    f = company(0.10, 0.20)
    for p in f.annual[-2:]:  # peak: last two fiscal years at 70%
        p.income.ebit = p.income.revenue * 0.70
    f.ttm.income.ebit = f.ttm.income.revenue * 0.70
    f.sic = 3674
    a, prov, _, anchors = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    bear, bull = scenarios(a, anchors).bear, scenarios(a, anchors).bull
    assert anchors and bear.ebit_margin_target < a.ebit_margin_target < bull.ebit_margin_target  # three views of the cycle
    assert 0.20 <= bear.ebit_margin_target < 0.30 and "MIDPOINT" in prov["ebit_margin_target"]
    f.sic = 7372  # non-cyclical keeps the old rule: within 5pt of today's margin
    b, _, _, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert b.ebit_margin_target >= 0.60


def test_cyclical_growth_capped_and_peak_margin_converges_faster():
    from app.engine.defaults import CYCLICAL_GROWTH_CAP, CYCLICAL_PEAK_CONVERGE
    f = company(0.24, 0.20)
    for p in f.annual[-2:] + [f.ttm]:
        p.income.ebit = p.income.revenue * 0.70
    f.sic = 3674
    a, prov, _, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert a.revenue_growth_y1 == CYCLICAL_GROWTH_CAP and "cyclical placeholder cap" in prov["revenue_growth_y1"]
    assert a.margin_converge_years == CYCLICAL_PEAK_CONVERGE
    f.sic = 7372
    b, _, _, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert b.revenue_growth_y1 > CYCLICAL_GROWTH_CAP and b.margin_converge_years == 5


def test_split_after_latest_filing_scales_shares():
    f = company(0.05, 0.2)
    plain = base_from_fundamentals(f, 100.0).diluted_shares
    split = base_from_fundamentals(f, 100.0, [(date(2030, 1, 1), 8.0)])
    old = base_from_fundamentals(f, 100.0, [(date(2000, 1, 1), 8.0)])
    assert split.diluted_shares == pytest.approx(plain * 8) and any("split" in w for w in split.warnings)
    assert old.diluted_shares == pytest.approx(plain)  # a split before the filing is already in the reported count


def test_low_margin_profitable_company_keeps_its_margin():
    f = company(0.05, 0.045)  # WMT-like: steady 4.5%
    a, prov, _, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert a.ebit_margin_target == pytest.approx(0.045, abs=0.01) and "PLACEHOLDER" not in prov["ebit_margin_target"]
    g = company(0.05, -0.05)
    b, prov, _, _ = derive_assumptions(g, MACRO, base_from_fundamentals(g, 100.0))
    assert b.ebit_margin_target == 0.10 and "PLACEHOLDER" in prov["ebit_margin_target"]


def test_cyclical_sic_secular_grower_is_not_capped():
    f = company(0.40, 0.30)  # NVDA-like: semis SIC, 40% CAGR, profitable every year
    f.sic = 3674
    a, prov, dq, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert a.revenue_growth_y1 > 0.15 and "cyclical" not in prov["revenue_growth_y1"]
    assert any("secular grower" in d["msg"] for d in dq)


def test_secular_grower_check_tolerates_a_year_without_ebit():
    # a cyclical-SIC fast grower with one fiscal year missing EBIT (IEP-like) crashed with TypeError; unknown profit != profitable
    f = company(0.40, 0.30)
    f.sic = 3674
    f.annual[1].income.ebit = None
    a, prov, dq, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert not any("secular grower" in d["msg"] for d in dq) and a.revenue_growth_y1 <= 0.15


def test_commodity_producer_growth_capped_lower_than_other_cyclicals():
    from app.engine.defaults import COMMODITY_GROWTH_CAP
    f = company(0.20, 0.10)
    f.sic = 1311  # oil & gas
    a, prov, _, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert a.revenue_growth_y1 == COMMODITY_GROWTH_CAP
    f.sic = 3674  # semis keep the looser cap
    b, _, _, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert b.revenue_growth_y1 > COMMODITY_GROWTH_CAP


def _with_quarters(f, shares, revs):
    f.quarterly = [q.model_copy(update={"income": q.income.model_copy(update={"diluted_shares": s, "revenue": r})}) for q, s, r in zip(f.quarterly[-len(shares):], shares, revs)]
    return f


@pytest.mark.parametrize("shares,revs,flagged", [([1e9] * 4, [10, 10, 10, 10], False), ([1e9, 1e9, 5e8, 5e8], [10] * 4, True),
                                                 ([1e9] * 4, [10, 10, 5, 5], True), ([1e9] * 4, [10, 9, 8, 7], False)])
def test_separation_warning(shares, revs, flagged):
    f = _with_quarters(company(0.04, 0.2), shares, revs)
    _, _, dq, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert any("corporate action" in d["msg"] for d in dq) is flagged

def test_utility_capex_fades_to_da_times_growth_others_unchanged():
    f = company(0.04, 0.22)
    for p in [*f.annual, f.ttm]:  # capex 3x D&A, like a rate-base builder
        p.cashflow.capex = p.income.revenue * 0.12
    base = base_from_fundamentals(f, price=50.0)
    plain, *_ = derive_assumptions(f, MACRO, base)
    assert plain.capex_pct_rev_start == pytest.approx(0.12)
    assert plain.da_pct_rev_end <= plain.capex_pct_rev_end <= plain.capex_pct_rev_start  # fades only when growth > terminal g
    f.sic = 4911
    u, prov, _, _ = derive_assumptions(f, MACRO, base)
    assert u.capex_pct_rev_start == pytest.approx(0.12)
    assert u.capex_pct_rev_end == pytest.approx(0.03 * (1 + u.terminal_growth))
    assert "utility" in prov["capex_pct_rev_end"]
    assert value(base, u, reverse=False).value_per_share > value(base, plain, reverse=False).value_per_share

def test_commodity_margin_target_ignores_boom_years():
    f = company(0.05, 0.10)
    for p, m in zip(f.annual, [0.10, 0.35, 0.35, 0.35, 0.10, 0.10]):  # 2021-22 boom
        p.income.ebit = p.income.revenue * m
    f.ttm.income.ebit = f.ttm.income.revenue * 0.10
    f.sic = 1311
    a, _, _, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert a.ebit_margin_target < 0.15  # latest-3 median ~10%, not all-years ~22%
    f.sic = 3674  # other cyclicals keep the all-years median
    b, _, _, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert b.ebit_margin_target > a.ebit_margin_target


def test_industry_beta_is_relevered_and_regression_wins():
    f = company(0.05, 0.2)
    base = base_from_fundamentals(f, 100.0)
    m = MacroInputs(risk_free=0.045, erp=0.05, industry_beta=0.8)
    a, prov, _, _ = derive_assumptions(f, m, base)
    de = (base.debt + base.leases) / (base.diluted_shares * 100.0)
    relevered = 0.8 * (1 + (1 - a.tax_rate) * de)
    assert a.beta == pytest.approx(relevered, rel=0.02) and "relevered" in prov["beta"]  # no regression: industry beta alone
    b, prov, _, _ = derive_assumptions(f, MacroInputs(risk_free=0.045, erp=0.05, beta_adjusted=1.1, industry_beta=0.8), base)
    assert b.beta == pytest.approx(BETA_REGRESSION_WEIGHT * 1.1 + (1 - BETA_REGRESSION_WEIGHT) * relevered, rel=0.02)  # 2/3 own + 1/3 industry
    assert "relevered" in prov["beta"] and "regression" in prov["beta"]
    c, _, _, _ = derive_assumptions(f, MacroInputs(risk_free=0.045, erp=0.05, beta_adjusted=1.1), base)
    assert c.beta == 1.1  # no industry row: regression alone


def _derive(growth, margin, beta):
    f = company(growth, margin)
    m = MacroInputs(risk_free=0.045, erp=0.05, beta_adjusted=beta)
    return derive_assumptions(f, m, base_from_fundamentals(f, 50.0))[:2]


def test_terminal_beta_reverts_to_market_from_both_sides():
    hi, prov = _derive(0.08, 0.20, 1.4)
    assert -0.05 <= hi.terminal_wacc_delta < 0 and "PLACEHOLDER" in prov["terminal_wacc_delta"]
    lo, prov = _derive(0.08, 0.20, 0.6)
    assert 0 < lo.terminal_wacc_delta <= 0.05 and "PLACEHOLDER" in prov["terminal_wacc_delta"]  # a mature low-beta firm drifts up to 1.0 too
    one, _ = _derive(0.08, 0.20, 1.0)
    assert one.terminal_wacc_delta == 0


def test_terminal_growth_is_capped_and_lower_for_shrinking_revenue():
    f = company(0.04, 0.22)
    base = base_from_fundamentals(f, 50.0)
    a, prov, *_ = derive_assumptions(f, MacroInputs(risk_free=0.06, erp=0.05, beta_adjusted=1.1), base)
    assert a.terminal_growth == 0.03 and "3%" in prov["terminal_growth"]  # rf - 0.25% = 5.75% is capped
    low, _, *_ = derive_assumptions(f, MacroInputs(risk_free=0.02, erp=0.05, beta_adjusted=1.1), base)
    assert low.terminal_growth == pytest.approx(0.0175)  # rf - 0.25% when that is below the cap
    s = company(-0.03, 0.22)
    a, prov, *_ = derive_assumptions(s, MacroInputs(risk_free=0.06, erp=0.05, beta_adjusted=1.1), base_from_fundamentals(s, 50.0))
    assert a.terminal_growth == 0.02 and "negative" in prov["terminal_growth"]


def test_terminal_roic_defaults_to_wacc_and_earns_a_premium_only_from_history():
    f = company(0.04, 0.22)
    a, prov, *_ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 50.0))
    assert a.terminal_roic == pytest.approx(a.wacc + 0.03) and "premium" in prov["terminal_roic"]  # ROIC ~60%: capped at +3 pts
    poor = company(0.04, 0.03)
    b, prov, *_ = derive_assumptions(poor, MACRO, base_from_fundamentals(poor, 50.0))
    assert b.terminal_roic == pytest.approx(b.wacc)
    short = company(0.04, 0.22)
    short.annual = short.annual[-2:]
    c, prov, *_ = derive_assumptions(short, MACRO, base_from_fundamentals(short, 50.0))
    assert c.terminal_roic == pytest.approx(c.wacc) and "fewer than 3" in prov["terminal_roic"]


def test_terminal_roic_charges_for_growth():
    f = company(0.04, 0.22)
    base = base_from_fundamentals(f, price=50.0)
    a, prov, *_ = derive_assumptions(f, MACRO, base)
    assert a.terminal_roic and prov["terminal_roic"]
    legacy = a.model_copy(update={"terminal_roic": None})
    tight = a.model_copy(update={"terminal_roic": 0.10})
    loose = a.model_copy(update={"terminal_roic": 0.60})
    v = lambda x: value(base, x, reverse=False)
    assert v(tight).value_per_share < v(loose).value_per_share  # lower ROIC = more reinvestment per unit of growth
    r = v(loose).forecast_terminal
    assert r.fcff == pytest.approx(r.nopat * (1 - a.terminal_growth / 0.60), rel=1e-6)
    assert v(legacy).value_per_share > 0

def test_tax_provenance_says_clamped_only_when_clamped():
    f = company(0.06, 0.2)
    for p in f.annual:
        p.income.pretax_income, p.income.income_tax = 100.0, 20.0  # 20% effective: inside 10-35%
    _, prov, _, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert "clamped" not in prov["tax_rate"]
    for p in f.annual:
        p.income.income_tax = 60.0  # 60%: clamped to 35%
    _, prov, _, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 100.0))
    assert "clamped" in prov["tax_rate"]


def test_share_count_crosschecked_against_market_cap():
    f = company(0.04, 0.22)  # shares from the fixture; a 4x market-cap implied count wins (multi-class filers like V)
    ok = base_from_fundamentals(f, 50.0)
    big = base_from_fundamentals(f, 50.0, market_cap=ok.diluted_shares * 1e6 * 50 * 4)
    assert big.diluted_shares == pytest.approx(ok.diluted_shares * 4) and any("disagrees" in w for w in big.warnings)
    assert base_from_fundamentals(f, 50.0, market_cap=ok.diluted_shares * 1e6 * 50 * 1.2).diluted_shares == ok.diluted_shares


def test_bull_scenario_valid_when_terminal_growth_sits_on_the_spread_bound():
    f = company(0.04, 0.22)
    a, *_ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 50.0))
    a = a.model_copy(update={"wacc_override": 0.0602, "risk_free": 0.0507, "terminal_growth": 0.0482, "terminal_wacc_delta": 0.0})  # DUK-like: g near rf, low WACC
    s = scenarios(a)
    assert s.bull.wacc + s.bull.terminal_wacc_delta - s.bull.terminal_growth >= 0.005 and s.bear.wacc == s.bull.wacc


def test_nwc_default_ignores_long_term_securities():
    # long-term marketable securities are cash-like for the bridge but are not current assets (#82)
    plain = company(0.04, 0.22)
    lts = company(0.04, 0.22)
    for i, p in enumerate(lts.annual):
        p.balance = p.balance.model_copy(update={"long_term_securities": 1.3e10 - i * 1e9})  # run-down, working capital flat
    a0, *_ = derive_assumptions(plain, MACRO, base_from_fundamentals(plain, 50.0))
    a1, *_ = derive_assumptions(lts, MACRO, base_from_fundamentals(lts, 50.0))
    assert a1.nwc_pct_delta_rev == pytest.approx(a0.nwc_pct_delta_rev)


def test_low_wacc_keeps_a_valid_spread():
    # high risk-free, minimum beta and ERP: the fix-up runs before validation (#194). With g capped at 3% and the low beta reverting up
    # in the terminal stage the spread is no longer tight here, so the default g stays; the fix-up remains as a guard.
    f = company(0.04, 0.22)
    a, prov, dq, _ = derive_assumptions(f, MacroInputs(risk_free=0.06, erp=0.02, beta_adjusted=0.2), base_from_fundamentals(f, 20.0))
    assert a.wacc + a.terminal_wacc_delta - a.terminal_growth >= 0.005 - 1e-9
    assert a.terminal_growth == 0.03


def test_sign_flip_in_revenue_history_does_not_crash():
    f = company(0.04, 0.22)
    f.annual[0].income = f.annual[0].income.model_copy(update={"revenue": -1e9})  # a restated/negative first year
    a, prov, dq, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 50.0))
    assert isinstance(a.revenue_growth_y1, float)
    assert any("CAGR undefined" in d["msg"] for d in dq)


def test_synthetic_rating_table_bounds():
    from app.engine.credit import synthetic_rating
    assert synthetic_rating(20.0) == ("AAA", 0.0040)
    assert synthetic_rating(8.5) == ("AAA", 0.0040) and synthetic_rating(8.49)[0] == "AA"
    assert synthetic_rating(2.7) == ("BBB", 0.0111)
    assert synthetic_rating(1.0)[0] == "CCC"
    assert synthetic_rating(-3.0) == ("D", 0.19)  # negative EBIT


def test_cost_of_debt_is_risk_free_plus_synthetic_spread():
    # company(): interest = 0.5% of revenue, EBIT margin 22% -> coverage 44x -> AAA, Kd = rf + 0.40%
    a, prov = _derive(0.04, 0.22, 1.0)
    assert a.cost_of_debt_pretax == pytest.approx(0.045 + 0.0040)
    assert "synthetic AAA" in prov["cost_of_debt_pretax"] and "historical interest / debt" in prov["cost_of_debt_pretax"]
    # thin coverage: margin 1.4% -> coverage 2.8x -> BBB
    a2, prov2 = _derive(0.04, 0.014, 1.0)
    assert a2.cost_of_debt_pretax == pytest.approx(0.045 + 0.0111) and "synthetic BBB" in prov2["cost_of_debt_pretax"]


def test_cost_of_debt_uses_last_tagged_interest_when_ttm_has_none():
    f = company(0.04, 0.22)
    f.ttm.income.interest_expense = None  # AAPL-style: interest no longer tagged
    a, prov = derive_assumptions(f, MACRO, base_from_fundamentals(f, 50.0))[:2]
    assert "FY2025 interest" in prov["cost_of_debt_pretax"] and a.cost_of_debt_pretax == pytest.approx(0.045 + 0.0040)


def test_stale_interest_is_not_used_for_coverage():
    f = company(0.04, 0.22)
    f.ttm.income.interest_expense = None
    for p in f.annual[-2:]:
        p.income.interest_expense = None  # only FY2020-2023 tagged: too old
    a, prov = derive_assumptions(f, MACRO, base_from_fundamentals(f, 50.0))[:2]
    assert "BBB spread, assumed" in prov["cost_of_debt_pretax"] and a.cost_of_debt_pretax == pytest.approx(0.045 + 0.0111)


def test_loss_maker_gets_assumed_b_spread_not_default():
    a, prov = _derive(0.10, -0.08, 1.2)
    assert a.cost_of_debt_pretax == pytest.approx(0.045 + 0.0321) and "not meaningful" in prov["cost_of_debt_pretax"]


def test_normalized_margin_is_median_of_recent_years():
    from app.engine.inputs import normalized_margin
    f = company(0.04, 0.22)
    assert normalized_margin(f) == pytest.approx(0.22)
    assert base_from_fundamentals(f, 50.0).norm_margin == pytest.approx(0.22)
    f.annual = f.annual[-2:]
    assert normalized_margin(f) is None  # fewer than 3 years


def test_damodaran_provenance_names_table_and_date():
    f = company(0.04, 0.22)
    m = MacroInputs(risk_free=0.045, erp=0.0423, industry_beta=0.9, industry_ev_ebitda=14, damodaran_asof="2026-01-01")
    _, prov, _, _ = derive_assumptions(f, m, base_from_fundamentals(f, 50.0))
    assert prov["equity_risk_premium"].startswith("damodaran:erp:2026-01-01")
    assert prov["exit_ebitda_multiple"].startswith("damodaran:ev_ebitda:2026-01-01")
    assert prov["beta"].startswith("damodaran:industry_beta:2026-01-01")
    _, prov, _, _ = derive_assumptions(f, MacroInputs(risk_free=0.045, erp=0.045, beta_adjusted=1.0), base_from_fundamentals(f, 50.0))
    assert "no Damodaran file" in prov["equity_risk_premium"] and "default 12x" in prov["exit_ebitda_multiple"]


def test_ttm_without_revenue_does_not_crash_growth_default():
    f = company(0.05, 0.2)
    f.ttm = f.ttm.model_copy(update={"income": f.ttm.income.model_copy(update={"revenue": None})})
    a, *_ = derive_assumptions(f, MACRO, base_from_fundamentals(f, price=50.0))  # was TypeError: None - 1 (Lennar's value history returned 500)
    assert a.revenue_growth_y1 is not None


def test_da_is_the_lower_of_3y_mean_and_ttm():
    f = company(0.04, 0.22)  # fy() gives every period D&A = 3% of revenue
    base = base_from_fundamentals(f, 50.0)
    a, prov, *_ = derive_assumptions(f, MACRO, base)
    assert a.da_pct_rev_start == pytest.approx(0.03) and "3y mean" in prov["da_pct_rev_start"]
    f.ttm = f.ttm.model_copy(update={"income": f.ttm.income.model_copy(update={"da": f.ttm.income.revenue * 0.02})})
    a, prov, *_ = derive_assumptions(f, MACRO, base)
    assert a.da_pct_rev_start == pytest.approx(0.02) and "TTM" in prov["da_pct_rev_start"]
    f.ttm = f.ttm.model_copy(update={"income": f.ttm.income.model_copy(update={"da": f.ttm.income.revenue * 0.05})})
    a, *_ = derive_assumptions(f, MACRO, base)
    assert a.da_pct_rev_start == pytest.approx(0.03)  # a higher TTM never raises it


def test_tax_rate_is_pooled_not_a_mean_of_ratios():
    f = company(0.04, 0.22)
    last = f.annual[-3:]
    for p, (pretax, tax) in zip(last, [(1000e6, 100e6), (1000e6, 100e6), (10e6, 9e6)]):  # a tiny year with a 90% rate must not drag the mean up
        p.income = p.income.model_copy(update={"pretax_income": pretax, "income_tax": tax})
    a, prov, *_ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 50.0))
    assert a.tax_rate == pytest.approx(209 / 2010) and "pooled" in prov["tax_rate"]


def test_one_off_charge_in_ttm_margin_uses_the_3y_median_start_margin():
    f = company(0.04, 0.22)
    hit = f.ttm.income.model_copy(update={"ebit": f.ttm.income.revenue * 0.05})  # a 17 pt dip against 22% history
    f.ttm = f.ttm.model_copy(update={"income": hit})
    a, prov, dq, _ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 50.0))
    assert a.ebit_margin_start > 0.2 and "one-off" in prov["ebit_margin_start"] and any(d["field"] == "ebit_margin_start" for d in dq)
    f.ttm = f.ttm.model_copy(update={"income": f.ttm.income.model_copy(update={"ebit": f.ttm.income.revenue * 0.45})})  # a jump up is not touched
    a, *_ = derive_assumptions(f, MACRO, base_from_fundamentals(f, 50.0))
    assert a.ebit_margin_start > 0.4
