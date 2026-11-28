"""Survivorship sensitivity bound: f=0 changes nothing, worse R never helps, placements bracket the neutral case."""
import pytest

from app.backtest import ic, survivorship as sv
from tests.test_ic import panel


def test_missing_fraction():
    assert sv.missing_fraction(27, 123) == pytest.approx(0.18)
    assert sv.missing_fraction(0, 0) == 0.0


def test_portfolio_f_zero_reproduces_and_worse_r_lowers_benchmark():
    zero = sv.adjust_portfolio(0.8, 0.5, 0.0)
    assert all(s.bench == pytest.approx(0.5) and s.rule == pytest.approx(0.8) and s.excess == pytest.approx(0.3) for s in zero)
    rows = {s.scenario: s for s in sv.adjust_portfolio(0.8, 0.5, 0.2)}
    assert rows["-100%"].bench < rows["-50%"].bench < rows["0%"].bench
    assert rows["universe average"].bench == pytest.approx(0.5)  # the benchmark's own return: nothing changes
    assert rows["-100%"].bench == pytest.approx(0.8 * 0.5 - 0.2)
    assert rows["-100%"].excess == pytest.approx(0.8 * 0.3)  # same proportion: excess shrinks by (1-f)
    assert rows["-100%"].excess_tilt < rows["-100%"].excess  # overweighting the failures costs the rule


def test_annualise():
    assert sv.annualise(1.0, 2) == pytest.approx(2 ** 0.5 - 1)
    assert sv.annualise(-1.0, 2) == -1.0


def test_ic_f_zero_reproduces_original():
    p = panel(n_dates=12, n_names=20, ret=lambda g, r: g + r.gauss(0, 0.2), months=(3,))
    base = ic.summarize([c for _, c, _ in ic.ic_series(p, 3)], 3)
    q = ic.quantile_spread(p, 3)
    for s in sv.adjust_ic(p, 3, 0.0):
        for c in s.cells.values():
            assert c.mean_ic == pytest.approx(base.mean) and c.t_nw == pytest.approx(base.t_nw) and c.spread == pytest.approx(q.spread.mean)


def test_ic_missing_names_added_and_placed():
    p = panel(n_dates=4, n_names=20, ret=lambda g, r: g, months=(3,))
    top = sv.add_missing(p, 3, 0.2, -0.5, "pessimistic")
    assert len(top) == len(p) + 4 * 5  # 20 * .2/.8 = 5 per date
    d = p[0].asof
    gs = sorted(o.gap for o in p if o.asof == d)
    assert all(o.gap >= gs[-4] for o in top if o.ticker.startswith("~") and o.asof == d)  # top quintile of 20 names
    low = sv.add_missing(p, 3, 0.2, -0.5, "optimistic")
    assert all(o.gap <= gs[3] for o in low if o.ticker.startswith("~") and o.asof == d)


def test_ic_pessimistic_hurts_optimistic_helps_and_sign_checks():
    p = panel(n_dates=40, n_names=30, ret=lambda g, r: g + r.gauss(0, 0.1), months=(3,))  # strong signal
    s = {x.scenario: x for x in sv.adjust_ic(p, 3, 0.2)}["-100%"]
    c = s.cells
    assert c["pessimistic"].mean_ic < c["uniform"].mean_ic < c["optimistic"].mean_ic
    assert c["pessimistic"].spread < c["optimistic"].spread
    assert c["optimistic"].holds
    # a milder R hurts the pessimistic case less
    s0 = {x.scenario: x for x in sv.adjust_ic(p, 3, 0.2)}["0%"]
    assert s0.cells["pessimistic"].mean_ic > c["pessimistic"].mean_ic


def test_ic_no_signal_stays_near_zero_and_is_not_significant():
    p = panel(n_dates=60, n_names=30, ret=lambda g, r: r.gauss(0, 0.2), months=(3,))
    for s in sv.adjust_ic(p, 3, 0.2):
        assert not s.cells["uniform"].holds
