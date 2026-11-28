from datetime import date, timedelta

import pytest

from app.backtest.valuewalk import buy_and_hold, grid, simulate

D0 = date(2024, 1, 1)


def days(closes, adj=None):
    adj = adj or closes
    return [(D0 + timedelta(days=i), c, a) for i, (c, a) in enumerate(zip(closes, adj))]


V100 = [(D0, 100.0)]


def test_buys_below_and_sells_above():
    r = simulate(days([100, 75, 70, 90, 125, 130]), V100, 0.2, 0.2)
    assert len(r.trades) == 1
    t = r.trades[0]
    assert (t.buy_price, t.sell_price, t.open) == (75, 125, False)
    assert r.total_return == pytest.approx(125 / 75 - 1)


def test_buys_on_first_day_when_already_cheap():
    r = simulate(days([70, 72, 74]), V100, 0.2, 0.2)
    assert r.trades[0].buy_date == D0


def test_never_triggers():
    r = simulate(days([90, 100, 110, 95]), V100, 0.2, 0.2)
    assert r.trades == [] and r.total_return == 0 and r.pct_invested == 0 and r.max_drawdown == 0
    assert buy_and_hold(days([90, 100, 110, 95]), V100).total_return == pytest.approx(95 / 90 - 1)


def test_open_position_marked_to_last_price():
    r = simulate(days([100, 75, 90, 100]), V100, 0.2, 0.2)
    assert r.trades[0].open and r.trades[0].sell_date is None
    assert r.total_return == pytest.approx(100 / 75 - 1)


def test_zero_thresholds_do_not_flap_same_day():
    r = simulate(days([100, 100]), V100, 0.0, 0.0)
    t = r.trades[0]
    assert t.buy_date == D0 and t.sell_date == D0 + timedelta(days=1)


def test_value_steps_between_points():
    d = days([100, 70, 60, 60])
    values = [(D0, 100.0), (D0 + timedelta(days=2), 50.0)]  # 60 is cheap vs 100 but not vs 50
    r = simulate(d, values, 0.2, 0.2)
    assert [t.buy_price for t in r.trades] == [70]  # bought day 2 under value 100, not again
    r2 = simulate(days([100, 100, 60, 60]), values, 0.2, 0.2)
    assert r2.trades == []  # 60 vs value 50 is not below the buy line


def test_days_before_first_value_are_skipped():
    first = D0 + timedelta(days=2)
    r = buy_and_hold(days([10, 20, 100, 110]), [(first, 100.0)])
    assert r.total_return == pytest.approx(0.10)


def test_returns_use_adj_close_signals_use_close():
    r = simulate(days([100, 75, 125], adj=[50, 30, 60]), V100, 0.2, 0.2)
    assert r.trades[0].buy_price == 75
    assert r.total_return == pytest.approx(60 / 30 - 1)


def test_grid_returns_one_result_per_pair():
    out = grid(days([100, 80, 120]), V100, [0.0, 0.1], [0.0, 0.1, 0.2])
    assert len(out) == 6 and {(r.buy_below, r.sell_above) for r in out} == {(b, s) for b in (0.0, 0.1) for s in (0.0, 0.1, 0.2)}
