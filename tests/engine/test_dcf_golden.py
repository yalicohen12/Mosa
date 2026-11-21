"""Hand-calculated golden case from docs/specs/phase-2-dcf-engine-ui.md section 8.1."""
import numpy as np
import pytest

from app.engine.dcf import params_from, value, value_per_share_batch
from app.engine.inputs import BaseInputs
from app.engine.schemas import Assumptions

BASE = BaseInputs(revenue_ttm=1000, fiscal_year_end=2025, debt=200, leases=50, minorities=0, preferred=0, cash=150,
                  diluted_shares=100, price=20.0, ticker="T")


def A(**kw):
    d = dict(horizon_years=5, revenue_growth_y1=0.10, revenue_growth_end=0.10, ebit_margin_start=0.20, ebit_margin_target=0.20,
             margin_converge_years=5, tax_rate=0.25, da_pct_rev_start=0.05, da_pct_rev_end=0.05, capex_pct_rev_start=0.06,
             capex_pct_rev_end=0.06, nwc_pct_delta_rev=0.10, sbc_pct_rev=0.0, wacc_override=0.10, risk_free=0.04, beta=1.0,
             equity_risk_premium=0.05, cost_of_debt_pretax=0.05, debt_weight=0.2, terminal_growth=0.03, exit_ebitda_multiple=10.0,
             mid_year=False)
    d.update(kw)
    return Assumptions(**d)


def test_gordon_end_year():
    r = value(BASE, A(), reverse=False)
    assert r.sum_pv_fcff == pytest.approx(654.5455, abs=1e-3)
    assert [round(x.fcff, 3) for x in r.forecast] == [144.0, 158.4, 174.24, 191.664, 210.830]
    assert r.forecast_terminal.fcff == pytest.approx(227.4040, abs=1e-3)
    assert r.terminal.tv_used == pytest.approx(3248.6287, abs=1e-3)
    assert r.terminal.pv_tv == pytest.approx(2017.1429, abs=1e-3)
    assert r.enterprise_value == pytest.approx(2671.6883, abs=1e-3)
    assert r.terminal.tv_share_of_ev == pytest.approx(0.7550, abs=1e-4)
    assert any("Terminal value" in w for w in r.warnings)
    assert r.equity_value == pytest.approx(2571.6883, abs=1e-3)
    assert r.value_per_share == pytest.approx(25.7169, abs=1e-4)
    assert r.upside == pytest.approx(25.7169 / 20 - 1, abs=1e-4)


def test_mid_year():
    r = value(BASE, A(mid_year=True), reverse=False)
    assert r.sum_pv_fcff == pytest.approx(686.4931, abs=1e-3)
    assert r.terminal.tv_used == pytest.approx(3407.1906, abs=1e-3)
    assert r.terminal.pv_tv == pytest.approx(2115.5973, abs=1e-3)
    assert r.enterprise_value == pytest.approx(2802.0903, abs=1e-3)
    assert r.value_per_share == pytest.approx(27.0209, abs=1e-4)


def test_exit_multiple_and_cross_reports():
    r = value(BASE, A(terminal_method="exit_multiple"), reverse=False)
    assert r.terminal.tv_used == pytest.approx(4026.275, abs=1e-2)
    assert r.terminal.pv_tv == pytest.approx(2500.0, abs=1e-2)
    assert r.enterprise_value == pytest.approx(3154.5455, abs=1e-2)
    assert r.value_per_share == pytest.approx(30.5455, abs=1e-3)
    assert r.terminal.implied_exit_multiple == pytest.approx(8.0686, abs=1e-3)
    assert r.terminal.implied_growth == pytest.approx(0.04527, abs=1e-4)


def test_sbc_addback_adds_exactly_pv_of_addbacks():
    base_v = value(BASE, A(), reverse=False).value_per_share
    r = value(BASE, A(sbc_pct_rev=0.02, sbc_treatment="addback"), reverse=False)
    rev = 1000 * 1.1 ** np.arange(1, 6)
    pv = (0.02 * rev / 1.1 ** np.arange(1, 6)).sum() + 0.02 * rev[-1] * 1.03 / 0.07 / 1.1 ** 5
    assert (r.value_per_share - base_v) * 100 == pytest.approx(pv, rel=1e-9)
    assert value(BASE, A(sbc_pct_rev=0.02), reverse=False).value_per_share == pytest.approx(base_v)  # expense: no change


def test_fade_and_margin_ramp():
    r = value(BASE, A(revenue_growth_y1=0.10, revenue_growth_end=0.03, ebit_margin_start=0.10), reverse=False)
    assert [round(x.growth, 4) for x in r.forecast] == [0.10, 0.0825, 0.065, 0.0475, 0.03]
    assert r.forecast[-1].revenue == pytest.approx(1000 * 1.10 * 1.0825 * 1.065 * 1.0475 * 1.03, rel=1e-12)
    assert [round(x.ebit_margin, 4) for x in r.forecast] == [0.12, 0.14, 0.16, 0.18, 0.20]


def test_negative_ebit_pays_no_tax():
    r = value(BASE, A(ebit_margin_start=-0.1, ebit_margin_target=-0.1), reverse=False)
    assert all(x.taxes == 0 for x in r.forecast)


def test_array_equals_scalar():
    rng = np.random.default_rng(0)
    n = 50
    g1, tgt, w, g = rng.uniform(0, 0.2, n), rng.uniform(0.05, 0.3, n), rng.uniform(0.07, 0.12, n), rng.uniform(0.0, 0.03, n)
    p = params_from(A())
    from dataclasses import replace
    vec = value_per_share_batch(BASE, replace(p, growth_y1=g1, growth_end=g1 * 0.3, margin_target=tgt, wacc=w, g=g))
    for i in range(n):
        a = A(revenue_growth_y1=float(g1[i]), revenue_growth_end=float(g1[i] * 0.3), ebit_margin_target=float(tgt[i]),
              wacc_override=float(w[i]), terminal_growth=float(g[i]))
        assert vec[i] == pytest.approx(value(BASE, a, reverse=False).value_per_share, rel=1e-12)


def test_invalid_spread_is_nan_in_array_mode():
    p = params_from(A())
    from dataclasses import replace
    out = value_per_share_batch(BASE, replace(p, wacc=np.array([0.10, 0.031]), g=0.03))
    assert not np.isnan(out[0]) and np.isnan(out[1])


def test_validation():
    with pytest.raises(ValueError, match="WACC must exceed"):
        A(wacc_override=0.032)
    with pytest.raises(ValueError, match="risk-free"):
        A(terminal_growth=0.05, risk_free=0.04)
    with pytest.raises(ValueError, match="growth_path"):
        A(growth_path=[0.1, 0.1])
    assert A(terminal_method="exit_multiple", wacc_override=0.032).terminal_method == "exit_multiple"  # warning only
    a = A()
    assert Assumptions.model_validate(a.model_dump()) == a


def test_full_bridge_lines():
    # #85: preferred and an after-tax pension deficit are deducted, equity-method stakes added; each line moves equity 1:1
    from dataclasses import replace
    a = A()
    plain = value(BASE, a, reverse=False)
    rich = replace(BASE, preferred=30, equity_investments=40, pension_deficit=100)
    full = value(rich, a, reverse=False)
    assert full.enterprise_value == pytest.approx(plain.enterprise_value)
    after_tax = 100 * (1 - a.tax_rate)
    assert full.equity_value == pytest.approx(plain.equity_value - 30 + 40 - after_tax)
    b = full.bridge
    assert (b.preferred, b.equity_investments) == (30, 40) and b.pension_deficit_after_tax == pytest.approx(after_tax)
    assert b.net_adjustments == pytest.approx(full.equity_value - full.enterprise_value)
    # the vectorised path (MC, reverse, heatmap) agrees with value()
    assert value_per_share_batch(rich, params_from(a))[0] == pytest.approx(full.value_per_share)


def test_implied_ronic_reported_and_equals_terminal_roic_when_set():
    from app.engine.dcf import value
    a = A(terminal_roic=0.15)
    r = value(BASE, a, reverse=False)
    assert r.terminal.implied_ronic == pytest.approx(0.15, rel=1e-9)


def test_implied_ronic_legacy_terminal_and_free_growth_warning():
    from app.engine.dcf import value
    r = value(BASE, A(), reverse=False)  # legacy: capex 6% vs D&A 5% of revenue, NWC 10% of the revenue change
    t = r.forecast_terminal
    expected = 0.03 * t.nopat / (t.capex - t.da + t.delta_nwc)
    assert r.terminal.implied_ronic == pytest.approx(expected)
    free = value(BASE, A(capex_pct_rev_start=0.05, capex_pct_rev_end=0.05, nwc_pct_delta_rev=0.0), reverse=False)
    assert free.terminal.implied_ronic is None and any("growth is free" in w for w in free.warnings)
    exit_m = value(BASE, A(terminal_method="exit_multiple"), reverse=False)
    assert exit_m.terminal.implied_ronic is None


def test_earnings_power_value_golden():
    from dataclasses import replace

    from app.engine.dcf import value
    base = replace(BASE, norm_margin=0.20, leases=0.0)
    r = value(base, A(), reverse=False)
    # hand calc: NOPAT = revenue x 20% x (1 - 25%); EPV firm = NOPAT / 10%; equity via the same bridge
    nopat = base.revenue_ttm * 0.20 * 0.75
    firm = nopat / 0.10
    eps = (firm + (r.equity_value - r.enterprise_value)) / base.diluted_shares
    assert r.epv is not None
    assert r.epv.nopat_norm == pytest.approx(nopat) and r.epv.epv_firm == pytest.approx(firm)
    assert r.epv.epv_per_share == pytest.approx(eps)
    assert r.epv.growth_value_per_share == pytest.approx(r.value_per_share - eps)
    if base.price:
        assert r.epv.price_growth_share == pytest.approx((base.price - eps) / base.price)


def test_earnings_power_absent_without_history_or_earnings():
    from dataclasses import replace

    from app.engine.dcf import value
    assert value(BASE, A(), reverse=False).epv is None  # no normalised margin
    assert value(replace(BASE, norm_margin=-0.05), A(), reverse=False).epv is None  # loss-maker: EPV not meaningful
