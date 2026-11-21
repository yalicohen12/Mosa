"""#70: per-field value gradient. The estimate V0 + g*dx (+ 0.5*c*dx^2 for curved fields) must track the true value
within 0.5% over 10 slider steps on each field, and computing it must cost less than 2x a plain valuation."""
import time

import pytest

from app.engine.dcf import value
from app.engine.gradient import CURVED, STEPS, gradient
from tests.engine.test_dcf_golden import BASE, A

# slider step per field (what one arrow-key press moves), as in the web app
SLIDER_STEP = {k: (0.1 if k == "exit_ebitda_multiple" else 0.01 if k == "beta" else 0.0005) for k in STEPS}


def vps(a, **upd):
    return value(BASE, a.model_copy(update=upd), reverse=False).value_per_share


@pytest.mark.parametrize("a", [
    A(),  # wacc_override set: risk_free/beta/erp do not apply
    A(wacc_override=None),  # computed WACC: risk_free, beta, ERP move it
    A(terminal_method="exit_multiple"),
    A(revenue_growth_end=None, terminal_growth=0.025),  # growth fades to terminal growth (coupled)
])
def test_estimate_tracks_true_value_over_ten_steps(a):
    g, c = gradient(BASE, a)
    assert g, "no fields"
    v0 = vps(a)
    for k, d in g.items():
        assert d is not None, k
        x0 = getattr(a, k)
        for n in range(1, 11):
            dx = n * SLIDER_STEP[k]
            est = v0 + d * dx + 0.5 * (c.get(k) or 0.0) * dx * dx
            true = vps(a, **{k: x0 + dx})
            assert est == pytest.approx(true, rel=0.005, abs=0.01), (k, n, est, true)


def test_fields_follow_the_assumptions():
    g, c = gradient(BASE, A())
    assert "wacc_override" in g and "risk_free" not in g and "exit_ebitda_multiple" not in g
    assert set(c) == {k for k in CURVED if k in g}
    g2, _ = gradient(BASE, A(wacc_override=None))
    assert {"risk_free", "beta", "equity_risk_premium"} <= set(g2) and "wacc_override" not in g2
    assert g2["beta"] < 0 and g2["ebit_margin_target"] > 0  # economic signs


def test_engine_flag_and_cost():
    a = A()
    r = value(BASE, a, reverse=False, gradient=True)
    assert r.gradient and r.curvature is not None
    assert value(BASE, a, reverse=False).gradient is None

    def best(f, n=30):
        ts = []
        for _ in range(n):
            t = time.perf_counter()
            f()
            ts.append(time.perf_counter() - t)
        return min(ts)
    # every perturbed set is valued in one vectorised call: the gradient costs about one more valuation
    plain = best(lambda: value(BASE, a, reverse=False))
    grad_only = best(lambda: gradient(BASE, a))
    assert grad_only < 2 * plain, (plain, grad_only)
