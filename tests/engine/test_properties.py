"""Property tests for the DCF engine (#86): economic monotonicity, vectorised == scalar, heatmap == value(),
reverse round-trips, and JSON-finite outputs at the LIMITS corners. Hypothesis searches the assumption space."""
import itertools
import json
from dataclasses import replace

import numpy as np
from hypothesis import HealthCheck, assume, given, settings
from hypothesis import strategies as st

from app.engine import montecarlo
from app.engine.dcf import apply_overrides, dcf_core, params_from, value
from app.engine.reverse import VARS, solve_reverse
from app.engine.schemas import LIMITS, Assumptions, AxisSpec
from app.engine.sensitivity import sensitivity
from tests.engine.test_dcf_golden import BASE

PROPS = settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.too_slow])


@st.composite
def assumptions(draw, method: str = "gordon", custom_path: bool = False, fade_to_g: bool = False) -> Assumptions:
    """Economically ordinary companies: positive margins, WACC above terminal growth by at least 1.5 pt."""
    n = draw(st.integers(5, 10))
    wacc = draw(st.floats(0.06, 0.14))
    rf = draw(st.floats(0.02, 0.05))
    g = draw(st.floats(-0.01, min(rf, wacc - 0.015)))
    g1 = draw(st.floats(-0.10, 0.30))
    kw = dict(
        horizon_years=n, revenue_growth_y1=g1, revenue_growth_end=None if fade_to_g else draw(st.floats(-0.02, 0.10)),
        ebit_margin_start=draw(st.floats(0.05, 0.40)), ebit_margin_target=draw(st.floats(0.05, 0.40)),
        margin_converge_years=draw(st.integers(1, n)), tax_rate=draw(st.floats(0.0, 0.35)),
        da_pct_rev_start=0.05, da_pct_rev_end=0.05, capex_pct_rev_start=draw(st.floats(0.02, 0.10)),
        capex_pct_rev_end=draw(st.floats(0.02, 0.10)), nwc_pct_delta_rev=draw(st.floats(0.0, 0.20)), sbc_pct_rev=0.0,
        wacc_override=wacc, risk_free=rf, beta=1.0, equity_risk_premium=0.05, cost_of_debt_pretax=0.05, debt_weight=0.2,
        terminal_growth=g, exit_ebitda_multiple=draw(st.floats(5.0, 20.0)), terminal_method=method, mid_year=draw(st.booleans()),
        growth_hold_years=draw(st.integers(0, 2)),
    )
    if custom_path:
        kw["growth_path"] = [g1 + (g - g1) * t / (n - 1) for t in range(n)]
    return Assumptions(**kw)


def vps(a: Assumptions, **upd) -> float:
    return value(BASE, a.model_copy(update=upd) if upd else a, reverse=False).value_per_share


@PROPS
@given(a=assumptions(), method=st.sampled_from(["gordon", "exit_multiple"]), d=st.floats(0.002, 0.03))
def test_value_falls_as_wacc_rises(a, method, d):
    a = a.model_copy(update={"terminal_method": method})
    assume(a.wacc_override + d <= LIMITS["wacc_override"][1])
    # only true when every cash flow is positive: discounting negative FCFF harder makes value less negative
    r = value(BASE, a, reverse=False)
    assume(all(row.fcff > 0 for row in r.forecast) and r.forecast_terminal is not None and r.forecast_terminal.fcff > 0)
    assert vps(a, wacc_override=a.wacc_override + d) < vps(a)


@PROPS
@given(a=assumptions(), d=st.floats(0.005, 0.05))
def test_value_rises_with_target_margin(a, d):
    assume(a.ebit_margin_target + d <= 0.80)
    assert vps(a, ebit_margin_target=a.ebit_margin_target + d) > vps(a)


@PROPS
@given(a=assumptions(), d=st.floats(0.005, 0.05))
def test_value_rises_with_growth_when_growth_pays(a, d):
    # growth adds value only when each extra dollar of revenue earns more than it costs to fund; require a clear margin
    # over reinvestment (NOPAT margin + D&A - capex - NWC per dollar of growth) so the property is economic, not luck
    nopat_margin = min(a.ebit_margin_start, a.ebit_margin_target) * (1 - a.tax_rate)
    assume(nopat_margin + a.da_pct_rev_end - max(a.capex_pct_rev_start, a.capex_pct_rev_end) - a.nwc_pct_delta_rev > 0.03)
    assume(a.revenue_growth_y1 + d <= LIMITS["revenue_growth_y1"][1])
    assert vps(a, revenue_growth_y1=a.revenue_growth_y1 + d) > vps(a)


@PROPS
@given(a=assumptions(fade_to_g=True), var=st.sampled_from(["revenue_growth_y1", "ebit_margin_target", "wacc", "terminal_growth",
                                                           "exit_ebitda_multiple", "capex_pct_rev"]),
       xs=st.lists(st.floats(-0.01, 0.01), min_size=2, max_size=6))
def test_vectorised_path_equals_scalar_path(a, var, xs):
    # every override goes through apply_overrides; the (n,) array result must equal n scalar valuations
    centre = {"wacc": a.wacc, "capex_pct_rev": a.capex_pct_rev_end}.get(var, getattr(a, var, None))
    vals = np.array([centre + x * (100 if var == "exit_ebitda_multiple" else 1) for x in xs])
    if var == "terminal_growth":
        vals = np.minimum(vals, min(a.risk_free, a.wacc - 0.01))
    if var == "capex_pct_rev":
        vals = np.clip(vals, 0.0, 0.40)
    p = params_from(a)
    batch = dcf_core(BASE, apply_overrides(a, p, {var: vals}))["value_per_share"]
    one = np.array([dcf_core(BASE, apply_overrides(a, p, {var: float(v)}))["value_per_share"][0] for v in vals])
    np.testing.assert_allclose(batch, one, rtol=1e-12, atol=1e-9)


@PROPS
@given(a=assumptions(fade_to_g=True), i=st.integers(0, 4), j=st.integers(0, 4))
def test_heatmap_cell_equals_value(a, i, j):
    # a heatmap cell is the valuation with those two inputs changed; same coupling (terminal growth ends the fade)
    x, y = AxisSpec(param="wacc", step=0.005, n=5), AxisSpec(param="terminal_growth", step=0.0025, n=5)
    grid = sensitivity(BASE, a, x, y)
    cell = grid.values[i][j]
    w, g = grid.x.values[j], grid.y.values[i]
    if cell is None:
        assert g > a.risk_free or w - g < 0.005 - 1e-12  # only infeasible cells may be blank
        return
    assert abs(cell - vps(a, wacc_override=w, terminal_growth=g)) < 1e-9 * max(1.0, abs(cell))


@PROPS
@given(a=st.one_of(assumptions(fade_to_g=True), assumptions(custom_path=True)), price=st.floats(3.0, 60.0))
def test_reverse_round_trips(a, price):
    base = replace(BASE, price=price)
    for var in VARS:
        r = solve_reverse(base, a, var)
        if r.solved:
            v = dcf_core(base, apply_overrides(a, params_from(a), {var: r.implied}))["value_per_share"][0]
            assert abs(v - price) / price < 1e-4, (var, r.implied, v, price)


def _corner_assumptions():
    """Every combination of LIMITS extremes for the inputs that drive blow-ups (growth, margin, WACC, terminal)."""
    keys = ["revenue_growth_y1", "ebit_margin_target", "wacc_override", "terminal_growth"]
    for combo in itertools.product(*[LIMITS[k] for k in keys]):
        kw = dict(zip(keys, combo))
        kw["terminal_growth"] = min(kw["terminal_growth"], 0.04, kw["wacc_override"] - 0.006)
        try:
            yield Assumptions(horizon_years=10, revenue_growth_end=None, ebit_margin_start=0.1, margin_converge_years=5, tax_rate=0.25,
                              da_pct_rev_start=0.05, da_pct_rev_end=0.05, capex_pct_rev_start=0.06, capex_pct_rev_end=0.06,
                              nwc_pct_delta_rev=0.1, sbc_pct_rev=0.0, risk_free=0.04, beta=1.0, equity_risk_premium=0.05,
                              cost_of_debt_pretax=0.05, debt_weight=0.2, exit_ebitda_multiple=10.0, **kw)
        except ValueError:
            continue  # the schema rejects it: nothing to serialise


def test_outputs_are_json_finite_at_limit_corners():
    n = 0
    for a in _corner_assumptions():
        for method in ("gordon", "exit_multiple"):
            am = a.model_copy(update={"terminal_method": method})
            json.dumps(value(BASE, am).model_dump(mode="json"), allow_nan=False)
            json.dumps(montecarlo.run(BASE, am, n=300, seed=1, breakeven=False).model_dump(mode="json"), allow_nan=False)
            n += 1
    assert n >= 16
