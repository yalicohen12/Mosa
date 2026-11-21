import time
from dataclasses import replace

import numpy as np
import pytest

from app.engine.dcf import value
from app.engine.montecarlo import default_config, run, sample
from app.engine.schemas import MCConfig, MCCorrelation, MCVariable
from tests.engine.test_dcf_golden import BASE, A


def test_reproducible_and_fast():
    a = A(mid_year=True)
    t = time.perf_counter()
    r1 = run(BASE, a, n=10000, seed=7)
    assert time.perf_counter() - t < 1.0
    r2 = run(BASE, a, n=10000, seed=7)
    assert r1.percentiles == r2.percentiles and r1.mean == r2.mean
    assert run(BASE, a, n=10000, seed=8).mean != r1.mean


def test_percentiles_prob_and_centering():
    a = A(mid_year=True)
    r = run(BASE, a, n=20000, seed=1)
    p = r.percentiles
    assert p["p5"] < p["p10"] < p["p25"] < p["p50"] < p["p75"] < p["p90"] < p["p95"]
    assert r.current_value == pytest.approx(value(BASE, a, reverse=False).value_per_share, rel=1e-12)
    assert 0.5 * r.current_value < p["p50"] < 1.5 * r.current_value
    # probability and price percentile are complementary and move with price
    lo = run(replace(BASE, price=p["p10"]), a, n=20000, seed=1)
    hi = run(replace(BASE, price=p["p90"]), a, n=20000, seed=1)
    assert lo.prob_above_price == pytest.approx(0.9, abs=0.01) and hi.prob_above_price == pytest.approx(0.1, abs=0.01)
    assert lo.prob_above_price + lo.price_percentile == pytest.approx(1.0, abs=1e-3)
    assert sum(r.histogram.counts) == 20000 and len(r.histogram.edges) == 41


def test_correlation_realised_and_constraints():
    a = A(mid_year=True)
    cfg = MCConfig(variables=[MCVariable(name="revenue_growth_y1", center=0.1, sd=0.05), MCVariable(name="ebit_margin_target", center=0.2, sd=0.05)],
                   correlations=[MCCorrelation(a="revenue_growth_y1", b="ebit_margin_target", rho=0.6)])
    d, _ = sample(a, cfg, 20000, np.random.default_rng(0))
    assert np.corrcoef(d["revenue_growth_y1"], d["ebit_margin_target"])[0, 1] == pytest.approx(0.6, abs=0.03)
    # tight WACC vs g forces rejections; every surviving draw respects the 1pt spread and g <= rf
    tight = A(wacc_override=0.04, terminal_growth=0.03, risk_free=0.04, mid_year=True)
    cfg2 = MCConfig(variables=[MCVariable(name="wacc", center=0.04, sd=0.01, min=0.03, max=0.25),
                               MCVariable(name="terminal_growth", center=0.03, sd=0.005, min=-0.02, max=0.04)])
    d2, rej = sample(tight, cfg2, 5000, np.random.default_rng(0))
    assert rej > 0.2 and np.all(d2["wacc"] - d2["terminal_growth"] >= 0.01 - 1e-12) and np.all(d2["terminal_growth"] <= 0.04)


def test_tornado_and_breakeven_and_exit_method():
    a = A(mid_year=True)
    r = run(BASE, a, n=5000, seed=3)
    assert {t.variable for t in r.tornado} == {v.name for v in default_config(a).variables}
    assert sum(t.variance_share for t in r.tornado) == pytest.approx(1.0)
    top = r.tornado[0]
    assert top.low_value != top.high_value
    wacc = next(t for t in r.tornado if t.variable == "wacc")
    assert wacc.spearman < 0 and wacc.low_value > wacc.high_value  # higher WACC, lower value
    assert r.breakeven and "wacc" in r.breakeven
    rx = run(BASE, A(terminal_method="exit_multiple", mid_year=True), n=2000)
    assert any(t.variable == "exit_ebitda_multiple" for t in rx.tornado) and not any(t.variable == "terminal_growth" for t in rx.tornado)


def test_bad_config():
    with pytest.raises(ValueError):
        MCVariable(name="wacc", center=0.1)  # normal needs sd
    with pytest.raises(ValueError):
        MCVariable(name="wacc", dist="triangular", center=0.2, low=0.1, high=0.15)
    cfg = MCConfig(variables=[MCVariable(name="wacc", center=0.1, sd=0.01), MCVariable(name="terminal_growth", center=0.02, sd=0.005),
                              MCVariable(name="revenue_growth_y1", center=0.1, sd=0.04)],
                   correlations=[MCCorrelation(a="wacc", b="terminal_growth", rho=0.9), MCCorrelation(a="wacc", b="revenue_growth_y1", rho=0.9),
                                 MCCorrelation(a="terminal_growth", b="revenue_growth_y1", rho=-0.9)])
    with pytest.raises(np.linalg.LinAlgError):
        sample(A(), cfg, 100, np.random.default_rng(0))  # not positive definite


def test_custom_growth_path_still_responds_to_growth_draw():
    a = A(growth_path=[0.10] * 5)
    cfg = default_config(a)
    wide = run(BASE, a, n=4000, seed=3)
    for v in cfg.variables:
        if v.name == "revenue_growth_y1":
            v.sd = 1e-6
    flat = run(BASE, a, cfg=cfg, n=4000, seed=3)
    assert wide.std > flat.std  # growth variable must move the value even with a custom path


def test_custom_path_mc_is_centred_on_the_path_value():
    a = A(growth_path=[0.03] * 5)  # far from revenue_growth_y1
    det = value(BASE, a, reverse=False).value_per_share
    r = run(BASE, a, n=6000, seed=5)
    assert abs(r.percentiles["p50"] / det - 1) < 0.15


def test_terminal_wacc_delta_draws_stay_finite():
    # beta reversion lowers the terminal discount rate (delta down to -5%); draws must respect the spread there,
    # otherwise dcf_core returns NaN and np.histogram raises "range [nan, nan] is not finite"
    a = A(terminal_wacc_delta=-0.03)
    r = run(BASE, a, n=2000)
    assert np.isfinite(r.percentiles["p50"])
    assert all(np.isfinite(t.low_value) and np.isfinite(t.high_value) for t in r.tornado)


def test_calibrated_widths_scale_with_company_history():
    from app.engine.montecarlo import GROWTH_SD_RANGE, MARGIN_SD_POOLED, calibrated_widths
    a = A(horizon_years=10)
    calm, wild = replace(BASE, growth_vol=0.03, margin_vol=0.01), replace(BASE, growth_vol=0.25, margin_vol=0.08)
    g_calm, m_calm = calibrated_widths(a, calm)
    g_wild, m_wild = calibrated_widths(a, wild)
    assert g_wild > g_calm and m_wild > m_calm
    assert GROWTH_SD_RANGE[0] <= g_calm and g_wild <= GROWTH_SD_RANGE[1]
    # no history -> pooled widths, not the old fixed 4 pt / 10%-of-margin guesses
    g0, m0 = calibrated_widths(a, BASE)
    assert m0 == MARGIN_SD_POOLED and g_calm < g0 < g_wild


def test_growth_weight_matches_engine_path():
    # a y1 draw moves log(revenue in year 5) by the fade weight; check against the engine numerically
    from app.engine.dcf import apply_overrides, dcf_core, params_from
    from app.engine.montecarlo import _growth_weight
    for kw in (dict(horizon_years=10), dict(horizon_years=5), dict(horizon_years=10, growth_hold_years=2),
               dict(horizon_years=5, growth_path=[0.1, 0.09, 0.08, 0.07, 0.06], revenue_growth_y1=0.1)):
        a = A(**kw)
        p = params_from(a)
        eps = 1e-4
        r0 = dcf_core(BASE, p, detail=True)["rev"][0, 4]
        r1 = dcf_core(BASE, apply_overrides(a, p, {"revenue_growth_y1": np.array([a.revenue_growth_y1 + eps])}), detail=True)["rev"][0, 4]
        approx = np.log(r1 / r0) / eps
        # d log(1+g)/dg = 1/(1+g): the weight leaves that factor out, so allow the growth-level slack
        assert abs(approx - _growth_weight(a)) / _growth_weight(a) < 0.12, (kw, approx, _growth_weight(a))


def test_run_uses_base_history_for_default_widths():
    a = A()
    narrow = run(replace(BASE, growth_vol=0.01, margin_vol=0.005), a, n=3000)
    wide = run(replace(BASE, growth_vol=0.30, margin_vol=0.10), a, n=3000)
    assert (wide.percentiles["p90"] - wide.percentiles["p10"]) > (narrow.percentiles["p90"] - narrow.percentiles["p10"])


def test_scenario_weights_must_sum_to_one():
    from pydantic import ValidationError

    from app.engine.schemas import ScenarioWeights
    assert ScenarioWeights().base == 0.5
    with pytest.raises(ValidationError):
        ScenarioWeights(bear=0.5, base=0.5, bull=0.5)


def test_mixture_is_bimodal_when_scenarios_are_far_apart():
    from app.engine.montecarlo import run_mixture
    from app.engine.schemas import ScenarioMixture, ScenarioSet, ScenarioWeights
    bear, base_a, bull = A(ebit_margin_target=0.05, ebit_margin_start=0.05), A(), A(ebit_margin_target=0.40, ebit_margin_start=0.40)
    mix = ScenarioMixture(scenarios=ScenarioSet(bear=bear, base=base_a, bull=bull), weights=ScenarioWeights(bear=0.5, base=0.0, bull=0.5))
    r = run_mixture(BASE, mix, n=4000, seed=7)
    assert r.mixture is not None and r.mixture.counts["base"] == 0 and sum(r.mixture.counts.values()) == 4000
    lo, hi = value(BASE, bear, reverse=False).value_per_share, value(BASE, bull, reverse=False).value_per_share
    mid = (lo + hi) / 2
    c, e = np.array(r.histogram.counts), np.array(r.histogram.edges)
    centres = (e[:-1] + e[1:]) / 2
    # two modes: more mass near each scenario than in the gap between them
    near_lo = c[np.abs(centres - lo) < 0.15 * (hi - lo)].sum()
    near_hi = c[np.abs(centres - hi) < 0.15 * (hi - lo)].sum()
    gap = c[np.abs(centres - mid) < 0.1 * (hi - lo)].sum()
    assert near_lo > 2 * gap and near_hi > 2 * gap
    assert r.current_value == pytest.approx(0.5 * lo + 0.5 * hi)


def test_mixture_with_all_weight_on_base_matches_single_run_distribution():
    from app.engine.montecarlo import run_mixture
    from app.engine.schemas import ScenarioMixture, ScenarioSet, ScenarioWeights
    a = A()
    mix = ScenarioMixture(scenarios=ScenarioSet(bear=a, base=a, bull=a), weights=ScenarioWeights(bear=0.0, base=1.0, bull=0.0))
    r = run_mixture(BASE, mix, n=3000, seed=3)
    single = run(BASE, a, n=3000, seed=3)
    assert r.percentiles["p50"] == pytest.approx(single.percentiles["p50"], rel=0.05)
