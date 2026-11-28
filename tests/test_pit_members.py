"""Point-in-time S&P 500 membership: who can be bought, the benchmark, the IC cross-section and the accounting of names left out."""
import random
from datetime import date, timedelta
from types import SimpleNamespace

from app.backtest.membership import Membership
from app.backtest.portfolio import Policy, Stock, equal_weight_hold, simulate
from app.services.ic_backtest import analyse
from app.services.portfolio_backtest import PortfolioBacktestService
from app.services.value_history import ValueHistory, ValuePoint

D0 = date(2020, 1, 1)
day = lambda i: D0 + timedelta(days=i)
VALUES = [(day(k * 60), 80, 100, 120) for k in range(8)]


def stock(t, closes, values=VALUES):
    return Stock(t, "Tech", [(day(i), c, c) for i, c in enumerate(closes)], values)


def test_membership_intervals_snapshot_and_ever():
    m = Membership([("A", date(2016, 12, 31), None), ("B", date(2016, 12, 31), date(2018, 1, 1)), ("C", date(2019, 5, 1), None), ("C", date(2015, 1, 1), date(2015, 2, 1))])
    assert m.is_member("A", date(2010, 1, 1))  # the snapshot counts from the start of time
    assert m.is_member("B", date(2017, 12, 31)) and not m.is_member("B", date(2018, 1, 1))  # added <= d < removed
    assert not m.is_member("C", date(2019, 4, 30)) and m.is_member("C", date(2019, 5, 1))
    assert not m.is_member("ZZZ", date(2020, 1, 1))
    assert m.ever(date(2018, 6, 1), date(2019, 1, 1)) == ["A"] and m.leaver("B") and not m.leaver("A")
    assert m.members_on(date(2019, 6, 1)) == {"A", "C"}


def test_cannot_buy_before_added_or_after_removed_but_keeps_holding_after_removal():
    cheap = stock("X", [70] * 250)  # cheap from the first day (value 100, buy below 20%)
    p = Policy(slots=1, buy_below=0.2, sell_above=0.5)
    assert simulate([cheap], p).trades[0].buy_date == day(0)
    late = simulate([cheap], p, member=lambda t, d: d >= day(100))  # joins on day 100
    assert late.trades[0].buy_date == day(100)
    never = simulate([cheap], p, member=lambda t, d: False)
    assert never.trades == []
    left = simulate([cheap], p, member=lambda t, d: d < day(50))  # bought while a member, leaves on day 50, still held
    assert len(left.trades) == 1 and left.trades[0].open and left.trades[0].buy_date == day(0)
    # sold at a high price while a member, then cheap again after leaving: not bought again
    sold = simulate([stock("X", [70] * 100 + [160] * 50 + [70] * 100)], p, member=lambda t, d: d < day(120))
    assert [t.buy_date for t in sold.trades] == [day(0)] and sold.trades[0].sell_date is not None


def test_benchmark_is_rebalanced_to_the_members_of_the_previous_day():
    a, b = stock("A", [100] * 100), stock("B", [100 + i for i in range(100)])  # B rises 1 per day, A is flat
    both = equal_weight_hold([a, b])
    only_b_late = equal_weight_hold([a, b], member=lambda t, d: t == "A" or d >= day(50))
    only_a = equal_weight_hold([a, b], member=lambda t, d: t == "A")
    assert only_a.total_return == 0.0
    assert 0 < only_b_late.total_return < both.total_return  # B only counts once it is a member
    # B joins on day 50: its return on day 50 is not counted, the first counted return is day 51
    assert abs(only_b_late.equity[50][1] - only_b_late.equity[49][1]) < 1e-12 and only_b_late.equity[51][1] > only_b_late.equity[50][1]


def test_ic_cross_section_uses_only_that_dates_members():
    rng = random.Random(1)
    stocks = []
    for i in range(20):
        closes = [100 * (1 + 0.001 * rng.random()) ** j for j in range(900)]
        vals = [(day(k * 60), 80, 100 * (1 + 0.1 * rng.random()), 120) for k in range(14)]
        stocks.append(stock(f"S{i:02d}", closes, vals))
    kept = {f"S{i:02d}" for i in range(12)}
    assert max(n for *_, n in analyse(stocks)[3][0].series) == 20
    assert max(n for *_, n in analyse(stocks, member=lambda t, d: t in kept)[3][0].series) == 12
    # a name that joins halfway only enters the later dates
    half = analyse(stocks, member=lambda t, d: t in kept or d >= day(400))[3][0].series
    assert {n for *_, n in half} == {12, 20}
    none = analyse(stocks, member=lambda t, d: False)
    assert none[0] == 0 and none[3][0].series == []


# -- service accounting ------------------------------------------------------------------------------------
TODAY = date(2026, 11, 21)
JOIN = date(2016, 12, 31)


class Hist:
    def get(self, t, years=10):
        if t == "NOFACTS":
            return ValueHistory(t, [], "no SEC filings")
        return ValueHistory(t, [ValuePoint(date(2016, 12, 31) + timedelta(days=90 * k), 100, 80, 100, 120, 100) for k in range(40)])


    def prices(self, t):  # the long price series the signal test uses
        d = [date(2016, 6, 1) + timedelta(days=i) for i in range(3700)]
        return SimpleNamespace(dates=d, close=[100.0] * len(d), adj_close=[100.0] * len(d))


class Mkt:
    def prices(self, t):
        if t == "NOPX":
            raise ValueError("no data")
        start = date(2019, 6, 1) if t == "RECYCLED" else date(2016, 6, 1)  # a recycled ticker's series starts years after the join
        bars = [SimpleNamespace(date=start + timedelta(days=i), close=100.0, adj_close=100.0) for i in range(3700)]
        return SimpleNamespace(bars=bars)


def service(m):
    return PortfolioBacktestService(Hist(), Mkt(), universe={"OK": "Tech"}, today=lambda: TODAY, background=False, members={}, pit=m)


def test_pit_universe_counts_every_name_with_a_reason():
    m = Membership([("OK", JOIN, None), ("LEFT", JOIN, date(2019, 1, 1)), ("NOPX", JOIN, None), ("RECYCLED", JOIN, date(2020, 1, 1)),
                    ("NOFACTS", JOIN, None), ("LATE", date(2022, 1, 1), None)])
    r = service(m).get(None, Policy(slots=3), pit_members=True)
    assert r.used == ["LATE", "LEFT", "OK"]
    assert set(r.skipped) == {"NOPX", "RECYCLED", "NOFACTS"}
    assert r.skipped["NOPX"].startswith("no prices") and r.skipped["RECYCLED"].startswith("recycled-ticker risk")
    pit = r.universe["pit"]
    assert pit["ever_members"] == 6 and pit["used"] == 3 and pit["skipped"] == 3 and pit["pending"] == 0
    assert pit["leavers"] == 2 and pit["leavers_used"] == 1  # LEFT used, RECYCLED not
    assert sum(pit["skipped_reasons"].values()) == 3 and "no prices" in pit["skipped_reasons"]
    assert "Survivorship is reduced, not removed" in pit["bias"]
    assert r.bound == []  # the missing-pool bound belongs to the other list
    assert service(m).get(None, Policy(slots=3)).used == ["OK"]  # toggle off: the market list is untouched
