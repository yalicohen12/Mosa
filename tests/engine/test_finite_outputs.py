"""Responses are serialised with allow_nan=False: no NaN/inf may reach a ValuationResult or MCResult (#83)."""
import itertools
import json
from dataclasses import replace

from app.engine.dcf import value
from app.engine.montecarlo import run
from app.engine.schemas import LIMITS
from tests.engine.test_dcf_golden import A, BASE


def _json_finite(model) -> None:
    json.dumps(model.model_dump(mode="json"), allow_nan=False)


def test_zero_terminal_ebitda_serialises_and_has_no_implied_multiple():
    # margin -5% + D&A 5% => EBITDA_N == 0, which made implied_exit_multiple -inf
    r = value(BASE, A(ebit_margin_start=-0.05, ebit_margin_target=-0.05), reverse=False)
    _json_finite(r)
    assert r.terminal.implied_exit_multiple is None


def test_negative_ebitda_and_negative_tv_give_no_implied_multiple():
    r = value(BASE, A(ebit_margin_start=-0.20, ebit_margin_target=-0.20), reverse=False)
    _json_finite(r)
    assert r.terminal.implied_exit_multiple is None


def test_constant_draws_give_zero_variance_shares():
    r = run(replace(BASE, revenue_ttm=0.0), A(), n=500)
    _json_finite(r)
    assert all(t.variance_share == 0 for t in r.tornado)


def test_limit_corners_are_json_finite():
    keys = ["revenue_growth_y1", "ebit_margin_target", "wacc_override"]
    for vals in itertools.product(*[LIMITS[k] for k in keys]):
        kw = dict(zip(keys, vals))
        if kw["wacc_override"] - 0.03 < 0.005:
            continue  # rejected by the Assumptions validator
        _json_finite(value(BASE, A(**kw), reverse=False))
