import time
from dataclasses import replace

import pytest

from app.engine.dcf import value
from app.engine.reverse import VARS, solve_reverse
from app.engine.schemas import AxisSpec
from app.engine.sensitivity import sensitivity
from tests.engine.test_dcf_golden import BASE, A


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


def test_sensitivity_says_why_cells_are_empty():
    # #266: empty cells used to render as blank rows with no explanation
    g = sensitivity(BASE, A(wacc_override=0.04, terminal_growth=0.03, risk_free=0.04))
    assert g.na_reason is not None
    for vr, rr in zip(g.values, g.na_reason):
        for v, r in zip(vr, rr):
            assert (v is None) == (r is not None)
    assert any(r == "spread_too_small" for row in g.na_reason for r in row)
    g2 = sensitivity(BASE, A(risk_free=0.025, terminal_growth=0.025))  # upper rows have g above the risk-free cap
    assert any(r == "growth_above_risk_free" for row in g2.na_reason for r in row)
    assert all(r is None for row in sensitivity(BASE, A(terminal_method="exit_multiple")).na_reason for r in row)


# --- one set of override rules (#81): reverse, heatmap and value() must agree when growth fades to g
FADE = dict(mid_year=True, horizon_years=10, revenue_growth_end=None, terminal_growth=0.02)
FIELD = {"revenue_growth_y1": "revenue_growth_y1", "ebit_margin_target": "ebit_margin_target", "wacc": "wacc_override",
         "terminal_growth": "terminal_growth"}


@pytest.mark.parametrize("var,target", [("revenue_growth_y1", 0.15), ("ebit_margin_target", 0.25), ("wacc", 0.09), ("terminal_growth", 0.03)])
def test_reverse_roundtrip_when_growth_fades_to_terminal(var, target):
    a = A(**FADE)
    price = value(BASE, A(**{**FADE, FIELD[var]: target}), reverse=False).value_per_share
    r = solve_reverse(replace(BASE, price=price), a, var)
    assert r.solved and r.implied == pytest.approx(target, abs=1e-6)


@pytest.mark.parametrize("method", ["gordon", "exit_multiple"])
def test_every_heatmap_cell_equals_value(method):
    a = A(**FADE, terminal_method=method)
    g = sensitivity(BASE, a)
    for i, yv in enumerate(g.y.values):
        for j, xv in enumerate(g.x.values):
            if g.values[i][j] is None:
                continue
            cell = A(**{**FADE, "terminal_method": method, "wacc_override": xv, FIELD.get(g.y.param, g.y.param): yv})
            assert g.values[i][j] == pytest.approx(value(BASE, cell, reverse=False).value_per_share, rel=1e-9), (i, j)


def test_growth_axis_moves_a_custom_path():
    a = A(growth_path=[0.12, 0.10, 0.08, 0.06, 0.04])
    g = sensitivity(BASE, a, AxisSpec(param="revenue_growth_y1", step=0.02, n=5), AxisSpec(param="ebit_margin_target", step=0.02, n=3))
    row = g.values[1]
    assert row[0] < row[2] < row[4]  # previously flat: every cell ignored y1 under a custom path
    assert row[2] == pytest.approx(value(BASE, a, reverse=False).value_per_share, rel=1e-12)
    r = solve_reverse(replace(BASE, price=row[4]), a, "revenue_growth_y1")
    assert r.solved and r.implied == pytest.approx(0.10 + 0.04, abs=1e-6)  # A() has y1 = 10%; the path shifted by +4 pt



def test_reverse_matches_scalar_bisection_and_round_trips():
    # #38: the batched zoom must find the same root as plain bisection (to 1e-6) and value at the root must equal price
    from dataclasses import replace as dc_replace

    import numpy as np

    from app.engine.dcf import apply_overrides, dcf_core, params_from
    from app.engine.reverse import VARS, solve_reverse
    from tests.engine.test_dcf_golden import BASE as GBASE
    from tests.engine.test_dcf_golden import A as GA

    def bisect(base, a, var, lo, hi):
        p = params_from(a)
        f = lambda x: dcf_core(base, apply_overrides(a, p, {var: x}))["value_per_share"][0] - base.price  # noqa: E731
        flo = f(lo)
        for _ in range(80):
            mid = (lo + hi) / 2
            if flo * f(mid) <= 0:
                hi = mid
            else:
                lo, flo = mid, f(mid)
        return (lo + hi) / 2

    rng = np.random.default_rng(7)
    checked = 0
    for _ in range(40):
        a = GA(horizon_years=int(rng.choice([5, 10])), revenue_growth_y1=float(rng.uniform(-0.05, 0.25)),
               ebit_margin_target=float(rng.uniform(0.05, 0.35)), wacc_override=float(rng.uniform(0.07, 0.12)))
        base = dc_replace(GBASE, price=float(rng.uniform(5, 40)))
        for var in VARS:
            r = solve_reverse(base, a, var)
            if not r.solved:
                continue
            p = params_from(a)
            v = dcf_core(base, apply_overrides(a, p, {var: r.implied}))["value_per_share"][0]
            assert abs(v - base.price) / base.price < 1e-4, (var, v, base.price)
            step = 1e-3
            assert abs(bisect(base, a, var, r.implied - step, r.implied + step) - r.implied) < 1e-6
            checked += 1
    assert checked > 50
