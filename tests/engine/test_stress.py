"""Macro stress templates (#108): own-history vs generic shocks, worsen-only rule, WACC override, MC integration."""
import pytest

from app.engine import montecarlo
from app.engine.dcf import value
from app.engine.patch import apply_patch
from app.engine.stress import TEMPLATES, build
from tests.engine.test_dcf_golden import BASE, A

# FY2007 margin 20%, FY2008 18%, FY2009 12% on revenue 1000 -> 850 (-15%)
GFC = {2007: (950.0, 190.0), 2008: (1000.0, 180.0), 2009: (850.0, 102.0)}


def test_templates_are_data_with_sources():
    for t in TEMPLATES.values():
        assert t.sources and t.label and t.description
    assert TEMPLATES["gfc_2008"].erp_change == pytest.approx(0.0206)
    assert TEMPLATES["rates_2022"].risk_free_change == pytest.approx(0.0236)


def test_gfc_uses_own_history_when_present():
    a = A(wacc_override=None)
    p = build("gfc_2008", a, GFC)
    assert p.basis == "own_history"
    assert p.revenue_change == pytest.approx(-0.15) and p.margin_change == pytest.approx(0.12 - 0.20)
    s, w = apply_patch(a, p.patch)
    assert s.growth_path[0] == pytest.approx(-0.15) and s.ebit_margin_start == pytest.approx(0.20 - 0.08)
    assert s.equity_risk_premium == pytest.approx(A().equity_risk_premium + 0.0206)
    assert s.cost_of_debt_pretax == pytest.approx(A().cost_of_debt_pretax + 0.033)


def test_gfc_replays_the_own_recovery_years():
    a = A(wacc_override=None)
    h = {**GFC, 2010: (935.0, 150.0), 2011: (1028.5, 170.0)}  # +10%, +10%
    p = build("gfc_2008", a, h)
    assert p.recovery_path == pytest.approx([0.10, 0.10])
    s, _ = apply_patch(a, p.patch)
    assert s.growth_path[:3] == pytest.approx([-0.15, 0.10, 0.10])


def test_recovery_never_rises_above_the_unstressed_path():
    a = A(wacc_override=None)  # golden: 10% growth every year
    h = {**GFC, 2010: (1020.0, 150.0), 2011: (1500.0, 170.0)}  # +20%, then +47% (an acquisition)
    p = build("gfc_2008", a, h)
    level, base = 1 - 0.15, 1.10
    for g in p.recovery_path:
        level *= 1 + g
        base *= 1.10
        assert level <= base + 1e-12
    assert any("capped" in n for n in p.notes)


def test_gfc_falls_back_to_generic_shock_without_history():
    p = build("gfc_2008", A(), {})
    assert p.basis == "generic" and p.revenue_change == -0.10 and p.margin_change == -0.03
    assert any("generic" in n for n in p.notes)


def test_shocks_only_make_things_worse():
    grew = {2019: (1000.0, 200.0), 2020: (1200.0, 260.0)}  # grew through 2020, margin up
    p = build("covid_2020", A(wacc_override=None), grew)
    assert p.revenue_change is None and p.margin_change is None
    assert [o.field for o in p.patch.ops] == ["cost_of_debt_pretax"]
    # year-1 growth already below the shock: no revenue op
    p2 = build("covid_2020", A(revenue_growth_y1=-0.2), {2019: (1000.0, 200.0), 2020: (950.0, 150.0)})
    assert p2.revenue_change is None and p2.margin_change == pytest.approx(150 / 950 - 0.2)


def test_wacc_override_moves_by_the_equivalent_change():
    a = A()  # golden assumptions carry wacc_override = 0.10
    p = build("rates_2022", a, {})
    (op,) = p.patch.ops
    assert op.field == "wacc_override" and op.value > 0.02
    s, _ = apply_patch(a, p.patch)
    assert s.wacc_override == pytest.approx(0.10 + op.value)


def test_stressed_values_are_lower_and_run_through_montecarlo():
    a = A(wacc_override=None)
    base_v = value(BASE, a, reverse=False).value_per_share
    for tid in TEMPLATES:
        s, _ = apply_patch(a, build(tid, a, GFC).patch)
        v = value(BASE, s, reverse=False).value_per_share
        assert v < base_v, tid
        mc = montecarlo.run(BASE, s, None, 1000, 1, breakeven=False)
        assert mc.current_value == pytest.approx(v)
