"""Residual income engine: golden example, invariants, MC, defaults. No network."""
import numpy as np
import pytest

from app.data.models import Financials, FinPeriod
from app.engine.defaults import MacroInputs
from app.engine.montecarlo import run as mc_run
from app.engine.residual_income import RIAssumptions, RIBase, RIParams, reverse_ri, ri_core, ri_sensitivity, ri_value
from app.engine.ri_defaults import derive_ri_assumptions, ri_base_from_financials, ri_scenarios
from app.engine.ri_montecarlo import run as ri_mc
from app.engine.schemas import AxisSpec


def A(**kw):
    d = dict(horizon_years=5, roe_start=0.15, roe_end=0.11, payout=0.5, cost_of_equity=0.10, terminal_growth=0.02, use_tangible=True, risk_free=0.04)
    d.update(kw)
    return RIAssumptions(**d)


BASE = RIBase(book_value_ps=10.0, tangible_bv_ps=10.0, total_bv_ps=12.0, price=11.0, diluted_shares=100.0)


def test_golden_three_years():
    # N=3 (via core), BV0=10, ROE .15/.13/.11, Ke .10, payout .5, g .02. Hand computation:
    # RI = .5, .3225, .1144875 ; BV3 = 12.07843125 ; RI4 = .1207843 ; TV = RI4/.08 = 1.509804
    pv = .5 / 1.1 + .3225 / 1.1 ** 2 + .1144875 / 1.1 ** 3
    tv = 0.01 * 12.07843125 / 0.08 / 1.1 ** 3
    r = ri_core(10.0, RIParams(0.15, 0.11, 0.5, 0.10, 0.02, 1.0, N=3), detail=True)
    assert r["ri"][0] == pytest.approx([0.5, 0.3225, 0.1144875])
    assert r["bv_open"][0] == pytest.approx([10, 10.75, 11.44875])
    assert r["value_per_share"][0] == pytest.approx(10 + pv + tv)
    assert r["value_per_share"][0] == pytest.approx(11.9410, abs=1e-3)


def test_no_excess_return_equals_book():
    a = A(roe_start=0.10, roe_end=0.10, persistence=1.0)
    assert ri_value(BASE, a, reverse=False).value_per_share == pytest.approx(10.0)


def test_monotonic():
    roe = np.linspace(0.05, 0.25, 20)
    v = ri_core(10.0, RIParams(roe, roe, 0.5, 0.10, 0.02))["value_per_share"]
    assert (np.diff(v) > 0).all()
    ke = np.linspace(0.07, 0.15, 20)
    v = ri_core(10.0, RIParams(0.15, 0.12, 0.5, ke, 0.02))["value_per_share"]
    assert (np.diff(v) < 0).all()


def test_persistence_lowers_value_when_excess_positive():
    assert ri_value(BASE, A(persistence=0.5), reverse=False).value_per_share < ri_value(BASE, A(), reverse=False).value_per_share


def test_nan_invalid_cells():
    v = ri_core(10.0, RIParams(0.15, 0.12, 0.5, np.array([0.10, 0.025]), 0.02))["value_per_share"]
    assert np.isfinite(v[0]) and np.isnan(v[1])  # Ke - g = 0.5 pt < 1 pt
    g = ri_sensitivity(BASE, A(), AxisSpec(param="cost_of_equity", step=0.03, n=7), AxisSpec(param="roe_end", step=0.01, n=3))
    assert any(c is None for r in g.values for c in r) and any(c is not None for r in g.values for c in r)


def test_validation():
    with pytest.raises(ValueError):
        A(terminal_growth=0.095, risk_free=0.10)  # Ke - g < 1pt
    with pytest.raises(ValueError):
        A(terminal_growth=0.05)  # g > rf


def test_sensitivity_centre_matches_value():
    a = A()
    g = ri_sensitivity(BASE, a)
    iy, ix = g.base_cell
    assert g.values[iy][ix] == pytest.approx(ri_value(BASE, a, reverse=False).value_per_share)


def test_reverse_roundtrip():
    a = A()
    target = ri_value(BASE, a.model_copy(update={"roe_end": 0.13}), reverse=False).value_per_share
    r = reverse_ri(RIBase(10.0, 10.0, 12.0, target, 100.0), a)
    assert r["roe_end"].solved and r["roe_end"].implied == pytest.approx(0.13, abs=1e-6)


def test_mc_ordering_repro_centre():
    a = A()
    r1, r2 = ri_mc(BASE, a, n=4000, seed=7), ri_mc(BASE, a, n=4000, seed=7)
    p = list(r1.percentiles.values())
    assert p == sorted(p)
    assert r1.percentiles == r2.percentiles
    assert r1.percentiles != ri_mc(BASE, a, n=4000, seed=8).percentiles
    assert r1.percentiles["p50"] == pytest.approx(r1.current_value, rel=0.08)
    assert r1.tornado and r1.breakeven and 0 <= r1.prob_above_price <= 1
    assert mc_run(BASE, a, n=500, seed=7).n == 500  # montecarlo.run dispatches on RIAssumptions


def test_mc_constraints():
    from app.engine.ri_montecarlo import default_config
    from app.engine.montecarlo import sample
    from app.engine.ri_montecarlo import _valid
    a = A(terminal_growth=0.03, cost_of_equity=0.045)
    d, rej = sample(a, default_config(a), 3000, np.random.default_rng(1), valid=_valid, pin={})
    assert (d["cost_of_equity"] - d["terminal_growth"] >= 0.01 - 1e-9).all() and (d["terminal_growth"] <= a.risk_free).all() and rej > 0


def _fp(label, eq, ni, tang=None, div=0.0, bb=0.0, sh=1e9, fy=None):
    return FinPeriod(label=label, fiscal_year=fy, equity_common=eq, tangible_equity=eq if tang is None else tang, net_income_common=ni,
                     diluted_shares=sh, dividends_common=div, buybacks=bb)


MACRO = MacroInputs(risk_free=0.04, erp=0.045, beta_adjusted=1.1)


def jpm_like():
    eq = [250e9, 275e9, 300e9, 320e9]
    ni = [48e9, 37e9, 50e9, 58e9]
    ann = [_fp(f"FY{2021 + i}", e, n, tang=e - 55e9, div=0.25 * n, bb=0.3 * n, sh=3e9, fy=2021 + i) for i, (e, n) in enumerate(zip(eq, ni))]
    return Financials(annual=ann, ttm=_fp("TTM", 330e9, 60e9, tang=275e9, div=15e9, bb=18e9, sh=2.9e9))


def sofi_like():
    ann = [_fp("FY2022", 5.0e9, -0.3e9, tang=3.0e9), _fp("FY2023", 5.5e9, -0.3e9, tang=3.4e9), _fp("FY2024", 6.5e9, 0.5e9, tang=4.5e9)]
    return Financials(annual=ann, ttm=_fp("TTM", 7.0e9, 0.4e9, tang=5.0e9, sh=1.1e9))


def test_defaults_jpm_like():
    f = jpm_like()
    a, prov, dq, _ = derive_ri_assumptions(f, MACRO, 200.0, 2900.0)
    assert a.use_tangible is False  # 55/320 = 17% < 20%
    assert 0.12 < a.roe_start < 0.25 and a.roe_start == pytest.approx(0.1830, abs=0.02)
    assert a.cost_of_equity == pytest.approx(0.04 + 1.1 * 0.045)
    assert a.roe_start >= a.roe_end >= 0 and a.payout == pytest.approx(0.55)
    assert not any("PLACEHOLDER" in v for v in prov.values())
    base = ri_base_from_financials(f, 200.0)
    assert base.total_bv_ps == pytest.approx(330e9 / 2.9e9) and base.diluted_shares == pytest.approx(2900.0)
    v = ri_value(base, a)
    assert np.isfinite(v.value_per_share) and v.value_per_share > 0
    sc = ri_scenarios(a)
    vals = [ri_value(base, sc[k], reverse=False).value_per_share for k in ("bear", "base", "bull")]
    assert vals[0] < vals[1] < vals[2]


def test_defaults_tangible_switch():
    f = jpm_like()
    f.ttm = _fp("TTM", 330e9, 60e9, tang=200e9, sh=2.9e9)
    a, *_ = derive_ri_assumptions(f, MACRO, 200.0, 2900.0)
    assert a.use_tangible is True and ri_base_from_financials(f, 200.0).book_value_ps == pytest.approx(200e9 / 2.9e9)


def test_defaults_sofi_like_placeholder():
    f = sofi_like()
    a, prov, dq, _ = derive_ri_assumptions(f, MACRO, 15.0, 1100.0)
    assert a.use_tangible is True  # goodwill+intangibles 2.0/7.0 = 29%
    assert a.roe_end == 0.10 and a.horizon_years == 10 and a.roe_start < 0.10
    assert "PLACEHOLDER" in prov["roe_end"] and any(d["field"] == "roe_end" for d in dq)
    base = ri_base_from_financials(f, 15.0)
    assert np.isfinite(ri_value(base, a).value_per_share)
    assert np.isfinite(ri_mc(base, a, n=1000).mean)


def test_base_uses_cover_share_count_when_close():
    f = jpm_like()
    assert ri_base_from_financials(f, 100.0).diluted_shares == pytest.approx(2900.0)  # TTM diluted, millions
    assert ri_base_from_financials(f, 100.0, shares_outstanding=2.7e9).diluted_shares == pytest.approx(2700.0)
    b = ri_base_from_financials(f, 100.0, shares_outstanding=9e9)  # >2x apart: distrust the cover count
    assert b.diluted_shares == pytest.approx(2900.0) and b.warnings


def test_high_roe_is_not_capped_at_25pct():
    f = Financials(annual=[_fp(f"FY{2021 + i}", 10e9 + i * 1e9, 4.2e9, fy=2021 + i) for i in range(4)])  # ~40% ROE
    a, _, _, _ = derive_ri_assumptions(f, MACRO, 100.0, 1000.0)
    assert a.roe_start > 0.30


def test_acquisition_and_ttm_gap_warnings():
    ann = [_fp("FY2022", 50e9, 5e9, fy=2022), _fp("FY2023", 52e9, 5e9, fy=2023), _fp("FY2024", 110e9, 4e9, fy=2024)]  # equity doubles
    f = Financials(annual=ann, ttm=_fp("TTM", 112e9, 25e9))
    _, _, dq, _ = derive_ri_assumptions(f, MACRO, 100.0, 1000.0)
    msgs = " ".join(d["msg"] for d in dq)
    assert "acquisition or restructuring suspected" in msgs and "TTM ROE" in msgs
