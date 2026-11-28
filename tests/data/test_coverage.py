"""15-ticker live coverage test (spec 8). Skipped unless RUN_NETWORK=1. Writes DATA_DIR/coverage_report.md."""
import os
from datetime import date

import pytest

from app import config
from app.data import service

pytestmark = [pytest.mark.network, pytest.mark.skipif(not os.environ.get("RUN_NETWORK"), reason="set RUN_NETWORK=1")]
NON_FIN = "AAPL MSFT NVDA AMZN KO XOM JNJ WMT HD CAT NFLX UBER TSLA".split()
FINANCIAL = ["JPM", "SOFI"]
NEED = ["revenue", "ebit", "da", "net_income"]
ALLOWED_GAPS = {("XOM", "sbc")}  # documented in docs/data/tag-mapping.md


@pytest.fixture(scope="module")
def funds(tmp_path_factory):
    config.DATA_DIR = tmp_path_factory.mktemp("data")  # conftest's per-test dir is function scoped
    return {t: service.get_fundamentals(t) for t in NON_FIN + FINANCIAL}


def codes(f):
    return {x.code for x in f.quality.flags}


def test_history_depth(funds):
    for t in NON_FIN:
        f = funds[t]
        assert len(f.annual) >= 8, t
        assert len(f.quarterly) >= 16, t
        assert f.ttm is not None, t
        assert (date.today() - f.annual[-1].period.end).days < 400, t


def test_critical_fields_present(funds):
    for t in NON_FIN:
        f = funds[t]
        missing = {c for c in codes(f) if c.startswith("missing:")}
        if t == "XOM":
            missing.discard("missing:shares")
        assert not missing, (t, missing)
        for p in (f.annual[-1], f.ttm):
            assert p.income.revenue and p.cashflow.cfo and p.income.net_income is not None, t
        assert f.shares_outstanding, t


def test_balance_sheets_balance(funds):
    for t in NON_FIN:
        assert "bs_imbalance" not in codes(funds[t]), t


def test_quarters_sum_to_fy(funds):
    for t in NON_FIN:
        f = funds[t]
        for fy in f.annual[-3:]:
            qs = [q for q in f.quarterly if fy.period.start < q.period.end <= fy.period.end]
            if len(qs) != 4:
                continue
            for fld in ("revenue", "net_income"):
                a = getattr(fy.income, fld)
                if a is None:
                    continue
                s = sum(getattr(q.income, fld) or 0 for q in qs)
                # XOM FY2023 differs ~1.5% because FY and quarters come from different restatement vintages
                assert abs(a - s) <= (0.02 if t == "XOM" else 0.005) * abs(a), (t, fy.period.end, fld, a, s)


def test_ttm_sane(funds):
    for t in NON_FIN:
        f = funds[t]
        assert 0.75 < f.ttm.income.revenue / f.annual[-1].income.revenue < 1.6, t


def test_financials_routed(funds):
    for t in FINANCIAL:
        assert funds[t].sector_model == "residual_income" and "sector_unsupported" in codes(funds[t]), t


def test_documented_gaps_flagged_and_no_fake_zero(funds):
    assert "sbc_missing" in codes(funds["XOM"]) and funds["XOM"].annual[-1].income.sbc is None
    assert "da_components" in codes(funds["MSFT"]) and "da_partial" not in codes(funds["MSFT"])
    assert "ebit_derived" in codes(funds["XOM"]) and "ebit_derived" in codes(funds["JNJ"])


def test_report(funds):
    lines = ["# Coverage report", "", "| ticker | model | FY | Q | ttm | last FY | flags |", "|---|---|---|---|---|---|---|"]
    for t, f in funds.items():
        notable = sorted(c for c in codes(f) if not c.startswith(("tag_fallback", "q4_shares", "quarter_gap")))
        lines.append(f"| {t} | {f.sector_model} | {len(f.annual)} | {len(f.quarterly)} | {'Y' if f.ttm else 'N'} | "
                     f"{f.annual[-1].period.end if f.annual else '-'} | {', '.join(notable)} |")
    (config.DATA_DIR / "coverage_report.md").write_text("\n".join(lines))


def test_da_components_for_filers_without_combined_tag():
    # #7: these report depreciation and intangible amortization as separate lines; D&A must include both
    # (AVGO used to get 0.57B instead of ~8.6B). Ratio bounds catch a lost component or a double count.
    for t in ["AVGO", "ORCL", "AMD"]:
        f = service.get_fundamentals(t)
        a = f.annual[-1].income
        assert "da_components" in codes(f) and "da_partial" not in codes(f), t
        assert 0.05 < a.da / a.revenue < 0.30, (t, a.da, a.revenue)


def test_history_split_adjusted():
    # #293: years only ever filed before a split are restated to today's basis (AAPL 4:1 2020, NVDA 4:1 + 10:1)
    for t in ["AAPL", "NVDA"]:
        f = service.get_fundamentals(t)
        s = [p.income.diluted_shares for p in f.annual if p.income.diluted_shares]
        assert max(s) / min(s) < 1.6, (t, s)


def test_ford_debt_gap_is_flagged_not_silent():
    # #290: Ford reports debt only in its own XBRL extension tags, which company facts omit; until raw XBRL is read (#284)
    # the valuation must be marked unreliable instead of using 0 debt silently
    f = service.get_fundamentals("F")
    assert any(x.code == "debt_missing" and x.severity == "critical" for x in f.quality.flags)


def test_orcl_debt_from_long_term_notes_payable():
    # ORCL tags its bonds only as LongTermNotesPayable; total debt must match its combined-debt disclosure (~$130B, not $7B)
    f = service.get_fundamentals("ORCL")
    assert f.annual[-1].balance.total_debt > 50e9
