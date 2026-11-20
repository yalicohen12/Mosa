"""Base-rate distributions over the stored universe (offline, synthetic facts)."""
from datetime import datetime, timezone

import pytest

from app.universe import baserates, service
from app.universe.models import Entity, Fact, FrameJob
from app.universe.repository import UniverseRepository

T0 = datetime(2026, 11, 21, tzinfo=timezone.utc)


def _fact(eid: str, tag: str, year: int, value: float) -> Fact:
    return Fact(market="US", entity_id=eid, source="sec-frames", taxonomy="us-gaap", tag=tag, period=f"CY{year}",
                value=value, unit="USD", currency="USD", period_end=None, accession=None)


def _seed(repo: UniverseRepository, rows: list[Fact], sic: dict[str, int]) -> None:
    ents = [Entity("US", e, e, None) for e in sorted({f.entity_id for f in rows})]
    repo.save_job("US", "sec-frames", FrameJob("us-gaap", "x", "USD", "CY0"), rows, ents, T0)
    for e, s in sic.items():
        repo.set_sic("US", e, s)


def test_revenue_prefers_first_tag_and_cagr_uses_start_year_size():
    rows = [
        _fact("A", "Revenues", 2015, 100e9), _fact("A", "SalesRevenueNet", 2015, 1.0),  # Revenues wins
        _fact("A", "Revenues", 2020, 100e9 * 1.1 ** 5),
        _fact("B", "RevenueFromContractWithCustomerExcludingAssessedTax", 2015, 2e9),
        _fact("B", "Revenues", 2020, 2e9 * 0.9 ** 5),
    ]
    data = baserates.panel(rows_of(rows))
    obs = {eid: v for eid, _, _, v in baserates.observations("rev_cagr_5y", data)}
    assert obs["A"] == pytest.approx(0.10) and obs["B"] == pytest.approx(-0.10)
    big = baserates.distribution("rev_cagr_5y", data, {}, bucket="100B+", min_n=1)
    assert big.n == 1 and big.percentiles and big.percentiles["p50"] == pytest.approx(0.10)
    assert (big.first_year, big.last_year) == (2015, 2015)


def test_margin_metrics_skip_missing_or_nonpositive_revenue():
    rows = [_fact("A", "Revenues", 2020, 0.0), _fact("A", "OperatingIncomeLoss", 2020, 5.0),
            _fact("B", "Revenues", 2020, 10.0), _fact("B", "OperatingIncomeLoss", 2020, 2.0),
            _fact("B", "PaymentsToAcquirePropertyPlantAndEquipment", 2020, 1.0)]
    data = baserates.panel(rows_of(rows))
    assert [v for *_, v in baserates.observations("ebit_margin", data)] == [pytest.approx(0.2)]
    assert [v for *_, v in baserates.observations("capex_pct_rev", data)] == [pytest.approx(0.1)]


def test_service_distribution_filters_by_sic2_and_hides_percentiles_below_min_n():
    repo = UniverseRepository()
    rows = []
    for i in range(12):  # 12 software companies (SIC 7372), margins 0.00..0.22
        rows += [_fact(f"S{i}", "Revenues", 2022, 5e9), _fact(f"S{i}", "OperatingIncomeLoss", 2022, 5e9 * 0.02 * i)]
    rows += [_fact("R", "Revenues", 2022, 5e9), _fact("R", "OperatingIncomeLoss", 2022, 5e9 * 0.9)]  # retailer outlier
    _seed(repo, rows, {**{f"S{i}": 7372 for i in range(12)}, "R": 5311})

    sw = service.distribution(repo, "ebit_margin", bucket="1B-10B", sic2=73)
    assert sw.n == 12 and sw.percentiles is not None
    assert sw.percentiles["p50"] == pytest.approx(0.11) and sw.percentiles["p95"] < 0.9
    assert service.distribution(repo, "ebit_margin", sic2=53).percentiles is None  # n=1 < min_n
    assert service.distribution(repo, "ebit_margin").n == 13


def test_unknown_metric_or_bucket_is_rejected():
    repo = UniverseRepository()
    with pytest.raises(ValueError, match="unknown metric"):
        service.distribution(repo, "pe_ratio")
    with pytest.raises(ValueError, match="size bucket"):
        service.distribution(repo, "ebit_margin", bucket="huge")


def rows_of(facts: list[Fact]) -> list[tuple[str, str, str, float]]:
    return [(f.entity_id, f.tag, f.period, f.value) for f in facts]
