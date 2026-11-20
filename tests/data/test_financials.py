"""Offline tests for the residual-income `financials` block (phase 5)."""
from datetime import date

from app.data.normalize import normalize, sector_model
from tests.data.test_normalize import build, fact, r

FY = [("2021-01-01", "2021-12-31", "2022-02-01"), ("2022-01-01", "2022-12-31", "2023-02-01"),
      ("2023-01-01", "2023-12-31", "2024-02-01"), ("2024-01-01", "2024-12-31", "2025-02-01")]


def dur(vals):
    return [r(s, e, v, f) for (s, e, f), v in zip(FY, vals)]


def inst(vals):
    return [r(None, e, v, f) for (s, e, f), v in zip(FY, vals)]


def jpm_like(**kw):
    """Full core tags + preferred + goodwill + NII, plus 2025 Q1-Q3 YTD for a TTM."""
    items = [fact("NetIncomeLoss", dur([10, 12, 14, 16]) + [r("2025-01-01", "2025-03-31", 5, "2025-05-01", "10-Q"), r("2024-01-01", "2024-03-31", 3, "2024-05-01", "10-Q")]),
             fact("NetIncomeLossAvailableToCommonStockholdersBasic", dur([9, 11, 13, 15])),
             fact("StockholdersEquity", inst([100, 110, 120, 130]) + [r(None, "2025-03-31", 140, "2025-05-01", "10-Q")]),
             fact("PreferredStockValue", inst([10, 10, 10, 10]) + [r(None, "2025-03-31", 10, "2025-05-01", "10-Q")]),
             fact("Goodwill", inst([20, 20, 20, 20])), fact("IntangibleAssetsNetExcludingGoodwill", inst([5, 5, 5, 5])),
             fact("WeightedAverageNumberOfDilutedSharesOutstanding", dur([50, 49, 48, 47]), "shares"),
             fact("PaymentsForRepurchaseOfCommonStock", dur([1, 2, 3, 4]) + [r("2025-01-01", "2025-03-31", 2, "2025-05-01", "10-Q"), r("2024-01-01", "2024-03-31", 1, "2024-05-01", "10-Q")]),
             fact("PaymentsOfDividendsCommonStock", dur([3, 3, 3, 3])),
             fact("InterestIncomeExpenseNet", dur([40, 41, 42, 43]))]
    return normalize(build(items + list(kw.get("extra", []))), ticker="J", cik=1, sic=6021, today=date(2025, 6, 1))


def test_routing():
    assert all(sector_model(s) == "residual_income" for s in (6021, 6199, 6211, 6141, 6022))
    assert sector_model(3571) == "fcff" and sector_model(6798) == "unsupported"


def test_jpm_like():
    f = jpm_like()
    a = f.financials.annual
    assert [p.label for p in a] == ["FY2021", "FY2022", "FY2023", "FY2024"]
    p = a[-1]
    assert p.equity_common == 120 and p.tangible_equity == 95  # 130 - 10 pref; - 20 gw - 5 intang
    assert p.net_income_common == 15 and p.diluted_shares == 47 and p.buybacks == 4 and p.dividends_common == 3 and p.nii == 43
    assert p.provision is None and p.deposits is None and p.loans is None  # optional, never fatal
    t = f.financials.ttm  # FY + Q1'25 YTD - Q1'24 YTD
    assert t.label == "TTM" and t.net_income_common == 16 + 5 - 3  # no 10-Q ni_common rows -> NetIncomeLoss fallback
    assert t.buybacks == 4 + 2 - 1 and t.equity_common == 130
    assert not [x for x in f.quality.flags if x.code.startswith("ri_")]
    assert "net_income" in f.quality.tags_used and "goodwill" not in f.quality.tags_used  # RI tags don't pollute FCFF tag report


def test_sofi_like_losses_and_no_optionals():
    items = [fact("NetIncomeLoss", dur([-5, -4, -3, 2])), fact("StockholdersEquity", inst([40, 50, 50, 60])),
             fact("WeightedAverageNumberOfDilutedSharesOutstanding", dur([500, 900, 950, 1100]), "shares")]
    f = normalize(build(items), ticker="S", cik=2, sic=6199, today=date(2025, 6, 1))
    p = f.financials.annual[-1]
    assert p.equity_common == 60 and p.tangible_equity is None and p.net_income_common == 2 and p.buybacks is None
    assert f.financials.annual[0].net_income_common == -5
    assert [x.code for x in f.quality.flags if x.code.startswith("ri_")] == []


def test_flags():
    f = normalize(build([fact("NetIncomeLoss", dur([1, 1])), fact("StockholdersEquity", inst([-1, -1, -1, -2]))]),
                  ticker="X", cik=3, sic=6021, today=date(2025, 6, 1))
    codes = {x.code for x in f.quality.flags}
    assert "ri_equity_negative" in codes and "ri_few_years" in codes
    g = normalize(build([fact("StockholdersEquity", inst([5, 5, 5, 5])), fact("Revenues", dur([9, 9, 9, 9]))]), ticker="X", cik=3, sic=6021, today=date(2025, 6, 1))
    assert "ri_no_ni" in {x.code for x in g.quality.flags}


def test_fcff_has_no_financials():
    f = normalize(build([fact("NetIncomeLoss", dur([1, 1, 1, 1]))]), ticker="A", cik=4, sic=3571, today=date(2025, 6, 1))
    assert f.financials is None


import os  # noqa: E402

import pytest  # noqa: E402


@pytest.mark.network
@pytest.mark.skipif(not os.environ.get("RUN_NETWORK"), reason="set RUN_NETWORK=1")
@pytest.mark.parametrize("t", ["JPM", "BAC", "SCHW", "SOFI", "COF"])
def test_live_financials(t):
    from app.data import service
    f = service.get_fundamentals(t)
    assert f.sector_model == "residual_income" and f.financials.annual
    last = f.financials.annual[-1]
    assert last.equity_common and last.equity_common > 0 and last.net_income_common is not None and last.diluted_shares > 1e6
