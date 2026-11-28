from datetime import date, timedelta

import pytest

from app.backtest.portfolio import Market, Policy, Stock, equal_weight_hold, simulate

D0 = date(2024, 1, 1)


def stock(t, closes, value=100.0, bear=None, bull=None, sector="A", quality=0.0, adj=None):
    adj = adj or closes
    days = [(D0 + timedelta(days=i), c, a) for i, (c, a) in enumerate(zip(closes, adj))]
    return Stock(t, sector, days, [(D0, bear if bear is not None else value * 0.8, value, bull if bull is not None else value * 1.2)], quality)


def test_single_slot_matches_the_single_stock_rule():
    r = simulate([stock("X", [100, 75, 70, 90, 125, 130])], Policy(slots=1, buy_below=0.2, sell_above=0.2))
    t = r.trades[0]
    assert (t.ticker, t.buy_price, t.sell_price, t.open) == ("X", 75, 125, False)
    assert r.total_return == pytest.approx(125 / 75 - 1)


def test_one_buy_with_two_slots_invests_half_the_money():
    r = simulate([stock("X", [100, 75, 150])], Policy(slots=2, buy_below=0.2, sell_above=0.9))
    assert r.total_return == pytest.approx(0.5 * (150 / 75 - 1))  # the other half sat in cash
    assert r.trades[0].open and r.trades[0].mark == 150 and r.avg_positions == pytest.approx(2 / 3)


def test_never_triggers_stays_in_cash():
    r = simulate([stock("X", [90, 100, 110])], Policy(slots=1))
    assert r.trades == [] and r.total_return == 0 and r.pct_invested == 0 and r.max_drawdown == 0


def test_one_slot_picks_the_deeper_discount_by_default():
    a, b = stock("A", [70, 70, 70]), stock("B", [60, 60, 60])
    assert simulate([a, b], Policy(slots=1)).trades[0].ticker == "B"


def test_conviction_weight_can_change_the_pick():
    # A is cheaper, but only B's bear case is above its price
    a = stock("A", [60, 60, 60], bear=40)
    b = stock("B", [70, 70, 70], bear=90)
    assert simulate([a, b], Policy(slots=1)).trades[0].ticker == "A"
    assert simulate([a, b], Policy(slots=1, w_discount=0, w_conviction=1)).trades[0].ticker == "B"


def test_quality_weight_can_change_the_pick():
    a, b = stock("A", [60, 60, 60], quality=0.1), stock("B", [70, 70, 70], quality=0.9)
    assert simulate([a, b], Policy(slots=1, w_discount=0, w_quality=1)).trades[0].ticker == "B"


def test_sector_cap_limits_positions_per_sector():
    s = [stock(t, [60, 60, 60], sector="A") for t in "XYZ"] + [stock("W", [70, 70, 70], sector="B")]
    r = simulate(s, Policy(slots=3, sector_cap=1))
    assert sorted(t.ticker for t in r.trades if t.open) in (["W", "X"], ["W", "Y"], ["W", "Z"])


def test_proceeds_compound_into_the_next_buy():
    a = stock("A", [75, 125, 125, 125, 125])
    b = stock("B", [100, 100, 60, 90, 90])  # cheap only after A is sold on day 2
    r = simulate([a, b], Policy(slots=1, buy_below=0.2, sell_above=0.2))
    assert [t.ticker for t in r.trades] == ["A", "B"]
    assert r.total_return == pytest.approx(125 / 75 * 90 / 60 - 1)


def test_returns_use_adj_close_signals_use_close():
    r = simulate([stock("X", [100, 75, 125], adj=[50, 30, 60])], Policy(slots=1))
    assert r.total_return == pytest.approx(60 / 30 - 1)


def test_equal_weight_hold_averages_daily_returns():
    r = equal_weight_hold([stock("X", [100, 110, 121]), stock("Y", [100, 100, 100])])
    assert r.total_return == pytest.approx((1.05) ** 2 - 1, rel=0.01)


def test_start_and_end_window_the_walk():
    s = [stock("X", [100, 75, 125, 100, 75, 125])]
    r = simulate(s, Policy(slots=1), start=D0 + timedelta(days=3))  # first trade can only start from day 3 on
    assert [t.buy_price for t in r.trades] == [75] and r.equity[0][0] == D0 + timedelta(days=3)
    r2 = simulate(s, Policy(slots=1), end=D0 + timedelta(days=2))
    assert r2.equity[-1][0] == D0 + timedelta(days=2) and r2.total_return == pytest.approx(125 / 75 - 1)
    assert equal_weight_hold(s, start=D0 + timedelta(days=3)).equity[0][0] == D0 + timedelta(days=3)


def test_a_prepared_market_gives_the_same_result():
    s = [stock("X", [100, 75, 125]), stock("Y", [100, 60, 130])]
    assert simulate(Market(s), Policy(slots=1)).total_return == simulate(s, Policy(slots=1)).total_return


def test_hold_one_is_buy_and_hold_over_the_window():
    from app.backtest.portfolio import hold_one

    days = [(D0 + timedelta(days=i), c, c) for i, c in enumerate([100, 110, 99, 120])]
    r = hold_one(days, start=D0 + timedelta(days=1))
    assert r.total_return == pytest.approx(120 / 110 - 1) and r.equity[0][0] == D0 + timedelta(days=1)
    assert r.max_drawdown == pytest.approx(99 / 110 - 1)
    assert hold_one(days, start=D0, end=D0 + timedelta(days=1)).total_return == pytest.approx(0.10)


def test_inverted_rule_buys_above_value_and_sells_below():
    r = simulate([stock("X", [100, 125, 130, 90, 60])], Policy(slots=1, buy_below=0.2, sell_above=0.2, invert=True))
    t = r.trades[0]
    assert (t.buy_price, t.sell_price, t.open) == (125, 60, False)  # bought 25% above value, sold 40% below it
    assert r.total_return == pytest.approx(60 / 125 - 1)


def test_inverted_rule_ranks_the_most_expensive_first_and_ignores_cheap_stocks():
    a, b, c = stock("A", [130, 130, 130]), stock("B", [160, 160, 160]), stock("C", [60, 60, 60])
    assert simulate([a, b, c], Policy(slots=1, invert=True)).trades[0].ticker == "B"
    assert [t.ticker for t in simulate([a, b, c], Policy(slots=3, invert=True)).trades] == ["B", "A"]  # C is cheap: never bought


def _naive(stocks, slots, B, S):
    """A deliberately plain re-implementation (no precomputed rows, no shared helpers) to cross-check `simulate`."""
    from bisect import bisect_right

    bars = {s.ticker: {d: (c, a) for d, c, a in s.days} for s in stocks}
    asofs = {s.ticker: [v[0] for v in s.values] for s in stocks}

    def value(s, d):
        i = bisect_right(asofs[s.ticker], d) - 1
        return s.values[i][2] if i >= 0 else None

    def stale(s, d):  # the value in force is more than 135 days old
        return (d - asofs[s.ticker][bisect_right(asofs[s.ticker], d) - 1]).days > 135

    dates = sorted({d for s in stocks for d in bars[s.ticker] if value(s, d) is not None})
    cash, pos, last = 1.0, {}, {}
    for d in dates:
        for t in pos:
            if d in bars[t]:
                last[t] = bars[t][d][1]
        for s in stocks:
            t = s.ticker
            if t in pos and pos[t][1] < d and d in bars[t] and (bars[t][d][0] >= value(s, d) * (1 + S) or stale(s, d)):
                cash += pos[t][0] * last[t]
                del pos[t]
        total = cash + sum(u * last[t] for t, (u, _) in pos.items())
        cands = sorted(((1 - bars[s.ticker][d][0] / value(s, d), s.ticker) for s in stocks
                        if s.ticker not in pos and d in bars[s.ticker] and value(s, d) and not stale(s, d) and bars[s.ticker][d][0] <= value(s, d) * (1 - B)), key=lambda x: -x[0])
        for _, t in cands:
            if len(pos) >= slots:
                break
            amt = min(cash, total / slots)
            if amt <= 0:
                break
            pos[t] = [amt / bars[t][d][1], d]
            last[t] = bars[t][d][1]
            cash -= amt
    return cash + sum(u * last[t] for t, (u, _) in pos.items()) - 1


@pytest.mark.parametrize("seed", range(8))
def test_simulate_matches_an_independent_naive_implementation(seed):
    import random

    rng = random.Random(seed)
    stocks = []
    for k in range(7):
        px, closes = 100.0, []
        for _ in range(250):
            px *= 1 + rng.gauss(0.0004, 0.025)
            closes.append(px)
        stocks.append(stock(f"S{k}", closes, value=rng.uniform(90, 130), sector="A"))
    for slots in (2, 3, 5):
        for b, s in ((0.0, 0.0), (0.1, 0.1), (0.05, 0.2)):
            r = simulate(stocks, Policy(slots=slots, buy_below=b, sell_above=s))
            assert r.total_return == pytest.approx(_naive(stocks, slots, b, s), rel=1e-9, abs=1e-12)


def test_cost_is_charged_on_every_buy_and_sell():
    from datetime import timedelta
    d0 = date(2024, 1, 1)
    days = [(d0 + timedelta(days=i), c, c) for i, c in enumerate([70, 70, 130])]  # buy at 70, sell at 130
    s = Stock("A", "T", days, [(d0, 80, 100, 120)])
    free = simulate([s], Policy(slots=1, buy_below=0.2, sell_above=0.2))
    paid = simulate([s], Policy(slots=1, buy_below=0.2, sell_above=0.2, cost=0.01))
    assert free.total_return == pytest.approx(130 / 70 - 1)
    assert paid.total_return == pytest.approx((130 / 70) * 0.99 * 0.99 - 1)


def test_stable_value_filter_skips_stocks_whose_value_swung_over_the_year():
    d0 = date(2024, 1, 1)
    days = [(d0 + timedelta(days=i), 50.0, 50.0) for i in range(600)]
    q = lambda k, v: (d0 + timedelta(days=90 * k), v * 0.8, v, v * 1.2)  # noqa: E731
    steady = Stock("S", "T", days, [q(k, 100) for k in range(6)])
    wild = Stock("W", "T", days, [q(k, 100 if k < 4 else 300) for k in range(6)])  # value tripled within the year
    free = simulate([steady, wild], Policy(slots=2))
    assert {t.ticker for t in free.trades} == {"S", "W"}
    f = simulate([steady, wild], Policy(slots=2, max_drift=0.5))
    # before the fifth point nothing is eligible (no year of history); from then on W's drift is 200%, so only S is bought
    assert {t.ticker for t in f.trades} == {"S"} and f.trades[0].buy_date >= d0 + timedelta(days=360)


def test_stale_value_forces_exit_and_blocks_buys():
    d0 = date(2024, 1, 1)
    days = [(d0 + timedelta(days=i), c, c) for i, c in enumerate([70] * 300)]  # cheap vs 100 the whole time
    s = Stock("A", "T", days, [(d0, 80, 100, 120)])  # one value, never refreshed
    r = simulate([s], Policy(slots=1))
    [t] = r.trades
    assert t.buy_date == d0 and t.sell_date == d0 + timedelta(days=136) and not t.open  # exited the first day past 135 days; not re-bought
    fresh = Stock("A", "T", days, [(d0 + timedelta(days=90 * k), 80, 100, 120) for k in range(4)])
    assert simulate([fresh], Policy(slots=1)).trades[0].open  # refreshed every quarter: held


def test_drift_uses_calendar_time_not_point_count():
    d0 = date(2024, 1, 1)
    days = [(d0 + timedelta(days=i), 50.0, 50.0) for i in range(700)]
    # a skipped quarter: points at 0, 91, 273, 365, 456 days; the year before day 456 is day ~91
    pts = [(d0 + timedelta(days=k), v * 0.8, v, v * 1.2) for k, v in ((0, 100), (91, 100), (273, 150), (365, 150), (456, 200))]
    dr = Stock("A", "T", days, pts).drift
    assert dr[d0 + timedelta(days=456)] == pytest.approx(200 / 100 - 1)  # not 200 / pts[0] by index
    assert dr[d0 + timedelta(days=300)] is None  # nothing about a year earlier
