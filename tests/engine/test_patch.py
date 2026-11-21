"""AssumptionPatch (#98): op semantics, clamping, path ops and cross-field validation."""
import pytest
from pydantic import ValidationError

from app.engine.patch import AssumptionPatch, PatchError, PatchOp, apply_patch, changes, growth_schedule
from tests.engine.test_dcf_golden import A


def P(*ops, label="t"):
    return AssumptionPatch(label=label, ops=[PatchOp(**o) for o in ops])


def test_set_add_mul():
    a = A()
    b, w = apply_patch(a, P({"field": "ebit_margin_target", "op": "set", "value": 0.25},
                            {"field": "revenue_growth_y1", "op": "add", "value": -0.02},
                            {"field": "exit_ebitda_multiple", "op": "mul", "value": 1.5}))
    assert (b.ebit_margin_target, b.revenue_growth_y1, b.exit_ebitda_multiple) == (0.25, pytest.approx(0.08), 15.0) and not w
    assert {c.field for c in changes(a, b)} == {"ebit_margin_target", "revenue_growth_y1", "exit_ebitda_multiple"}


def test_clamps_with_warning_never_silently():
    b, w = apply_patch(A(), P({"field": "beta", "op": "set", "value": 9.0}, {"field": "horizon_years", "op": "add", "value": 0.4}))
    assert b.beta == 3.0 and any("beta" in m and "clamped" in m for m in w)
    assert b.horizon_years == 5  # rounded, within limits


def test_wacc_override_add_starts_from_the_computed_wacc():
    a = A(wacc_override=None)
    b, _ = apply_patch(a, P({"field": "wacc_override", "op": "add", "value": 0.01}))
    assert b.wacc_override == pytest.approx(a.wacc + 0.01)


def test_revenue_growth_end_none_uses_terminal_growth_for_add():
    a = A(revenue_growth_end=None)
    b, _ = apply_patch(a, P({"field": "revenue_growth_end", "op": "add", "value": 0.01}))
    assert b.revenue_growth_end == pytest.approx(a.terminal_growth + 0.01)


@pytest.mark.parametrize("n", [5, 10])
def test_path_ops_materialise_the_schedule(n):
    a = A(horizon_years=n, revenue_growth_y1=0.10, revenue_growth_end=0.04, margin_converge_years=min(5, n))
    sched = growth_schedule(a)
    assert len(sched) == n and sched[0] == pytest.approx(0.10) and sched[-1] == pytest.approx(0.04)
    b, w = apply_patch(a, P({"field": "growth_path", "op": "path_add", "value": -0.05, "years": [1, 2]}))
    assert b.growth_path[:2] == pytest.approx([0.05, sched[1] - 0.05]) and b.growth_path[2:] == pytest.approx(sched[2:]) and not w
    c, _ = apply_patch(a, P({"field": "growth_path", "op": "path_set", "value": 0.0}))
    assert c.growth_path == [0.0] * n


def test_schedule_matches_the_engine():
    from app.engine.dcf import value
    from tests.engine.test_dcf_golden import BASE
    a = A(horizon_years=8, revenue_growth_y1=0.12, revenue_growth_end=0.03, growth_hold_years=2, margin_converge_years=5)
    r = value(BASE, a, reverse=False)
    assert [row.growth for row in r.forecast] == pytest.approx(growth_schedule(a))


def test_path_year_beyond_horizon_is_ignored_with_warning():
    b, w = apply_patch(A(horizon_years=5), P({"field": "growth_path", "op": "path_set", "value": 0.0, "years": [7]}))
    assert any("beyond" in m for m in w)


def test_horizon_change_resizes_path_and_converge_years():
    a = A(horizon_years=10, margin_converge_years=8, growth_path=[0.1] * 9 + [0.03])
    b, w = apply_patch(a, P({"field": "horizon_years", "op": "set", "value": 5}))
    assert len(b.growth_path) == 5 and b.margin_converge_years == 5 and len(w) == 2


def test_cross_field_violation_raises_patch_error():
    with pytest.raises(PatchError, match="terminal"):
        apply_patch(A(), P({"field": "terminal_growth", "op": "set", "value": 0.06}))


def test_op_field_mismatch_is_rejected_at_parse_time():
    with pytest.raises(ValidationError):
        PatchOp(field="beta", op="path_add", value=0.1)
    with pytest.raises(ValidationError):
        PatchOp(field="growth_path", op="set", value=0.1)
    with pytest.raises(ValidationError):
        PatchOp(field="beta", op="set", value=1.0, years=[1])
