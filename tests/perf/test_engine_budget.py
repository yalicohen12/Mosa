"""Performance budgets for the live slider loop (#38, plan 04 section 15). Median of repeated runs on AAPL-sized inputs.
Budgets are the dev-box targets x SLACK so shared CI runners don't flake; run with `pytest -m perf -s` to see timings."""
import os
import statistics
import time

import pytest

from app.engine import montecarlo
from app.engine.dcf import value
from tests.engine.test_dcf_golden import A, BASE

pytestmark = pytest.mark.perf
SLACK = float(os.environ.get("MOSA_PERF_SLACK", "3"))


def _median_ms(fn, runs: int) -> float:
    fn()  # warm-up (imports, numpy caches)
    ts = []
    for _ in range(runs):
        t = time.perf_counter()
        fn()
        ts.append(time.perf_counter() - t)
    return statistics.median(ts) * 1e3


def test_valuation_with_reverse_within_budget():
    a = A(horizon_years=10)
    ms = _median_ms(lambda: value(BASE, a, reverse=True), 20)
    print(f"value(reverse=True): {ms:.2f} ms")
    assert ms <= 3.0 * SLACK


def test_monte_carlo_10k_within_budget():
    a = A(horizon_years=10)
    ms = _median_ms(lambda: montecarlo.run(BASE, a, n=10_000), 5)
    print(f"montecarlo.run(10k): {ms:.1f} ms")
    assert ms <= 100.0 * SLACK
