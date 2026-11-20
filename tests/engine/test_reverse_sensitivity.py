import time
from dataclasses import replace

import pytest

from app.engine.dcf import value
from app.engine.reverse import VARS, solve_reverse
from app.engine.sensitivity import sensitivity
from app.engine.schemas import AxisSpec
from tests.engine.test_dcf_golden import A, BASE


def test_reverse_roundtrip_all_variables():
    a = A(mid_year=True)
    for var in VARS:
        # pick a price the model can reach by moving just this variable
        target = {"revenue_growth_y1": 0.15, "ebit_margin_target": 0.25, "wacc": 0.09, "terminal_growth": 0.02}[var]
        kw = {"revenue_growth_y1": "revenue_growth_y1", "ebit_margin_target": "ebit_margin_target", "wacc": "wacc_override",
              "terminal_growth": "terminal_growth"}[var]
        price = value(BASE, A(mid_year=True, **{kw: target}), reverse=False).value_per_share
        base = replace(BASE, price=price)
        r = solve_reverse(base, a, var)
        assert r.solved and r.implied == pytest.approx(target, abs=1e-6), var
        applied = A(mid_year=True, **{kw: r.implied})
        assert value(base, applied, reverse=False).value_per_share == pytest.approx(price, abs=0.01)


def test_reverse_unsolvable_and_na():
    r = solve_reverse(replace(BASE, price=1e6), A(), "revenue_growth_y1")
    assert not r.solved and r.reason == "price is above value even at year-1 growth 60.0%"
    r = solve_reverse(replace(BASE, price=0.01), A(), "revenue_growth_y1")
    assert not r.solved and r.reason == "price is below value even at year-1 growth -20.0%"
    # value falls as WACC rises, so an unreachable high price is closest at the LOWER WACC bound (#194)
    r = solve_reverse(replace(BASE, price=1e6), A(), "wacc")
    assert not r.solved and r.reason.startswith("price is above value even at WACC 3.")  # first feasible grid point above g + 0.5 pt
    assert solve_reverse(BASE, A(terminal_method="exit_multiple"), "terminal_growth").reason == "n/a for exit multiple"
    assert not solve_reverse(replace(BASE, price=None), A(), "wacc").solved


def test_reverse_speed():
    t = time.perf_counter()
    value(BASE, A(), reverse=True)
    assert time.perf_counter() - t < 0.1  # spec target <20ms for the 4 solves; generous bound for CI


def test_sensitivity_center_matches_value_and_shape():
    a = A(mid_year=True)
    g = sensitivity(BASE, a)
    assert (len(g.values), len(g.values[0])) == (7, 9) and g.base_cell == (3, 4)
    assert g.values[3][4] == pytest.approx(value(BASE, a, reverse=False).value_per_share, rel=1e-12)
    assert g.x.values[4] == pytest.approx(0.10) and g.y.values[3] == pytest.approx(0.03)
    assert g.values[3][0] > g.values[3][8]  # higher WACC -> lower value


def test_sensitivity_invalid_cells_are_none_and_exit_axis():
    g = sensitivity(BASE, A(wacc_override=0.04, terminal_growth=0.03, risk_free=0.04))  # wacc 4% - g up to 4.75% -> invalid cells
    assert any(v is None for row in g.values for v in row)
    g2 = sensitivity(BASE, A(terminal_method="exit_multiple"))
    assert g2.y.param == "exit_ebitda_multiple" and all(v is not None for r in g2.values for v in r)
    g3 = sensitivity(BASE, A(), AxisSpec(param="revenue_growth_y1", step=0.02, n=5), AxisSpec(param="ebit_margin_target", step=0.02, n=3))
    assert g3.values[1][2] == pytest.approx(value(BASE, A(), reverse=False).value_per_share, rel=1e-12)
