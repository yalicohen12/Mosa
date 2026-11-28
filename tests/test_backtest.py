"""Offline tests of the point-in-time backtest (synthetic SEC facts and prices)."""
import math
from datetime import date, timedelta

import numpy as np
import pytest

from app.backtest import metrics
from app.backtest.pit import PriceSeries, beta_as_of, facts_as_of, value_on
from app.backtest.runner import CompanyData, MarketData, Skip, evaluate, sector

USD = 1e6


def _fy(tag, y, v, filed=None, unit="USD"):
    return tag, unit, {"start": f"{y}-01-01", "end": f"{y}-12-31", "val": v, "form": "10-K", "fy": y, "fp": "FY",
                       "filed": filed or f"{y + 1}-02-15", "accn": f"a{y}"}


def _inst(tag, y, v, unit="USD", ns="us-gaap"):
    return tag, unit, {"end": f"{y}-12-31", "val": v, "form": "10-K", "fy": y, "fp": "FY", "filed": f"{y + 1}-02-15", "accn": f"a{y}"}, ns


def company_facts(years=range(2009, 2017), extra=()):
    rows = []
    for i, y in enumerate(years):
        rev = 1000 * USD * 1.06 ** i
        rows += [_fy("Revenues", y, rev), _fy("OperatingIncomeLoss", y, 0.18 * rev), _fy("NetIncomeLoss", y, 0.12 * rev),
                 _fy("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", y, 0.16 * rev),
                 _fy("IncomeTaxExpenseBenefit", y, 0.04 * rev), _fy("DepreciationDepletionAndAmortization", y, 0.05 * rev),
                 _fy("PaymentsToAcquirePropertyPlantAndEquipment", y, 0.06 * rev), _fy("NetCashProvidedByUsedInOperatingActivities", y, 0.2 * rev),
                 _fy("ShareBasedCompensation", y, 0.01 * rev), _fy("InterestExpense", y, 5 * USD),
                 _fy("WeightedAverageNumberOfDilutedSharesOutstanding", y, 100e6, unit="shares")]
    facts: dict = {"cik": 1, "entityName": "Synth", "facts": {"us-gaap": {}, "dei": {}}}
    for tag, unit, r in [*rows, *extra]:
        facts["facts"]["us-gaap"].setdefault(tag, {"units": {}})["units"].setdefault(unit, []).append(r)
    for y in years:
        for tag, unit, r, ns in [_inst("CashAndCashEquivalentsAtCarryingValue", y, 200 * USD), _inst("LongTermDebt", y, 300 * USD),
                                 _inst("Assets", y, 2000 * USD), _inst("StockholdersEquity", y, 1000 * USD),
                                 _inst("EntityCommonStockSharesOutstanding", y, 100e6, unit="shares", ns="dei")]:
            facts["facts"][ns].setdefault(tag, {"units": {}})["units"].setdefault(unit, []).append(r)
    return facts


def series(start=date(2008, 1, 1), end=date(2023, 12, 31), drift=0.0003, beta=1.0, market=None, seed=1, split=None):
    rng = np.random.default_rng(seed)
    dates, d = [], start
    while d <= end:
        if d.weekday() < 5:
            dates.append(d)
        d += timedelta(days=1)
    if market is None:
        r = drift + 0.01 * rng.standard_normal(len(dates))
    else:
        m = np.diff(np.log(market.adj_close), prepend=math.log(market.adj_close[0]))
        r = drift + beta * m + 0.004 * rng.standard_normal(len(dates))
    adj = list(50 * np.exp(np.cumsum(r)))
    return PriceSeries(dates=dates, close=adj, adj_close=adj, splits=[split] if split else [])


def market_data():
    spy = series(seed=7)
    return MarketData(index=spy, rf=[(date(2010, 1, 1), 0.03), (date(2016, 1, 1), 0.02)], erp=[(date(2014, 1, 1), 0.05)])


def test_facts_as_of_drops_rows_filed_later():
    f = company_facts(extra=[_fy("Revenues", 2013, 9e12, filed="2017-03-01")])  # a later restatement of FY2013
    cut = facts_as_of(f, date(2014, 12, 31))
    revs = cut["facts"]["us-gaap"]["Revenues"]["units"]["USD"]
    assert max(r["end"] for r in revs) == "2013-12-31" and all(r["val"] < 1e12 for r in revs)
    assert "Revenues" in facts_as_of(f, date(2030, 1, 1))["facts"]["us-gaap"]
    assert facts_as_of(f, date(2005, 1, 1))["facts"] == {}


def test_price_series_close_and_total_return():
    s = PriceSeries(dates=[date(2020, 1, 2), date(2020, 1, 3), date(2021, 1, 4)], close=[10, 11, 20], adj_close=[9, 10, 18])
    assert s.close_on(date(2020, 1, 5)) == 11  # weekend -> Friday's close
    assert s.close_on(date(2020, 6, 1)) is None  # no bar within a week: not trading
    assert s.total_return(date(2020, 1, 3), date(2021, 1, 4)) == pytest.approx(0.8)
    assert s.total_return(date(2020, 1, 3), date(2023, 1, 1)) is None  # series ended (delisted)
    assert value_on([(date(2020, 1, 1), 0.1), (date(2021, 1, 1), 0.2)], date(2020, 12, 31)) == 0.1


def test_beta_as_of_recovers_known_beta_and_ignores_later_prices():
    spy = series(seed=3)
    s = series(market=spy, beta=1.5, seed=4)
    b = beta_as_of(s, spy, date(2015, 12, 31))
    assert b == pytest.approx(0.67 * 1.5 + 0.33, abs=0.08)
    later = PriceSeries(s.dates, s.close, s.adj_close[:2000] + [x * 3 for x in s.adj_close[2000:]])  # 2015-08 onwards changes
    assert beta_as_of(later, spy, date(2014, 12, 31)) == pytest.approx(beta_as_of(s, spy, date(2014, 12, 31)))
    assert beta_as_of(s, spy, date(2009, 6, 30)) is None  # under two years of history


def test_evaluate_is_point_in_time():
    m = market_data()
    px = series(market=m.index, beta=1.1, seed=5)
    asof = date(2014, 12, 31)
    plain = evaluate(CompanyData("SYN", 1, 3571, company_facts(), px), m, asof, mc_n=500)
    future = company_facts(extra=[_fy("Revenues", 2013, 5000 * USD, filed="2016-02-01"),  # restatement filed later
                                  _fy("OperatingIncomeLoss", 2013, -900 * USD, filed="2016-02-01")])
    again = evaluate(CompanyData("SYN", 1, 3571, future, px), m, asof, mc_n=500)
    assert again["base"] == pytest.approx(plain["base"]) and again["prob_above_price"] == plain["prob_above_price"]
    assert plain["fy_end"] == "2013-12-31" and plain["rf"] == 0.03 and plain["erp"] == 0.05
    assert plain["bear"] <= plain["base"] <= plain["bull"] and 0 <= plain["prob_above_price"] <= 1
    assert plain["ratio_base"] == pytest.approx(plain["base"] / plain["price"])
    assert plain["excess_3y"] == pytest.approx(plain["ret_3y"] - plain["mkt_3y"])


def test_evaluate_skips():
    m = market_data()
    px = series(market=m.index, seed=6)
    with pytest.raises(Skip, match="13 months"):
        evaluate(CompanyData("SYN", 1, 3571, company_facts(years=range(2009, 2012)), px), m, date(2014, 12, 31))
    with pytest.raises(Skip, match="model"):
        evaluate(CompanyData("BNK", 1, 6021, company_facts(), px), m, date(2014, 12, 31))
    late = PriceSeries([d for d in px.dates if d.year >= 2016], *[[v for d, v in zip(px.dates, c) if d.year >= 2016] for c in (px.close, px.adj_close)])
    with pytest.raises(Skip, match="no price"):
        evaluate(CompanyData("IPO", 1, 3571, company_facts(), late), m, date(2014, 12, 31))


def test_evaluate_skips_when_the_share_count_cannot_be_trusted():
    m = market_data()
    px = series(market=m.index, seed=6)
    facts = company_facts()
    facts["facts"]["us-gaap"].pop("WeightedAverageNumberOfDilutedSharesOutstanding")  # multi-class filers (Visa) tag it per class, so none survives
    with pytest.raises(Skip, match="share count"):
        evaluate(CompanyData("VIS", 1, 3571, facts, px), m, date(2014, 12, 31))


def _obs(n_dates=4, n=30, signal=1.0, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for d in range(n_dates):
        for i in range(n):
            ratio = float(np.exp(rng.normal(0, 0.4)))
            ex = signal * math.log(ratio) + 0.05 * rng.standard_normal()
            out.append(metrics.Obs(f"T{i}", f"201{d}-12-31", "A" if i % 2 else "B", ratio,
                                   1 / (1 + math.exp(-4 * math.log(ratio))), {3: ex}))
    return out


def test_rank_ic_and_quintiles():
    good, noise = _obs(signal=1.0), _obs(signal=0.0)
    ic = metrics.rank_ic(good, 3)
    assert ic["mean_ic"] > 0.8 and ic["t_stat"] > 5 and ic["dates"] == 4 and ic["n"] == 120
    assert abs(metrics.rank_ic(noise, 3)["mean_ic"]) < 0.2
    q = metrics.quintiles(good, 3)
    assert [x["bucket"] for x in q] == [1, 2, 3, 4, 5] and q[0]["mean_excess"] < q[-1]["mean_excess"]
    assert sum(x["n"] for x in q) == 120
    assert metrics.rank_ic([], 3)["mean_ic"] is None


def test_calibration_skill_sign():
    c = metrics.calibration(_obs(signal=1.0), 3)
    assert c["n"] == 120 and c["skill"] > 0 and sum(b["n"] for b in c["bins"]) == 120
    flipped = [metrics.Obs(o.ticker, o.asof, o.group, o.ratio, 1 - o.prob, o.excess) for o in _obs(signal=1.0)]
    assert metrics.calibration(flipped, 3)["skill"] < 0
    assert metrics.calibration([], 3)["n"] == 0


def test_ratio_summary_and_sector():
    s = metrics.ratio_summary(_obs(), "asof")
    assert len(s) == 4 and all(r["p25"] <= r["median"] <= r["p75"] for r in s)
    assert sector(2834) == "Health care" and sector(1311) == "Energy" and sector(7372) == "Technology" and sector(None) == "Unknown"
    assert sector(5331) == "Consumer discretionary" and sector(2080) == "Consumer staples" and sector(4911) == "Utilities"


def test_evaluate_blends_the_industry_beta_by_sic():
    from app.data.models import IndustryRow
    m = market_data()
    px = series(market=m.index, beta=1.1, seed=5)
    asof = date(2014, 12, 31)
    plain = evaluate(CompanyData("SYN", 1, 3571, company_facts(), px), m, asof, mc_n=0)
    m.industry = {"Computers/Peripherals": IndustryRow(name="Computers/Peripherals", unlevered_beta=2.5, operating_margin=0.1, ev_ebitda=12.0, pe=20.0)}
    with_ind = evaluate(CompanyData("SYN", 1, 3571, company_facts(), px), m, asof, mc_n=0)
    assert with_ind["wacc"] > plain["wacc"]  # a high industry beta pulls the discount rate up from the regression's


def test_forward_return_separates_delisted_from_missing():
    from app.backtest.pit import DELIST_RETURN, forward_return
    s = PriceSeries(dates=[date(2020, 1, 2), date(2020, 6, 1)], close=[10, 5], adj_close=[10, 5])
    end = date(2022, 1, 1)
    r, st = forward_return(s, date(2020, 1, 2), date(2021, 1, 4), end)  # last bar 19 months before the data ends: stopped trading
    assert st == "delisted" and r == pytest.approx((5 / 10) * (1 + DELIST_RETURN) - 1)
    assert forward_return(s, date(2020, 1, 2), date(2023, 1, 1), end) == (None, "missing")  # horizon beyond the data: nobody has it
    assert forward_return(s, date(2020, 1, 2), date(2020, 6, 3), end)[1] == "ok"
    live = PriceSeries(dates=[date(2020, 1, 2), date(2021, 12, 30)], close=[10, 11], adj_close=[10, 11])  # still trading, just a gap
    assert forward_return(live, date(2020, 1, 2), date(2021, 6, 1), end) == (None, "missing")
