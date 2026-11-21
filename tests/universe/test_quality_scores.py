"""Quality scores across the universe (#105 leftover): formulas match the engine, ranking and the peer ladder."""
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.quality_peers import MIN_N, QualityPeerService
from app.universe import quality_scores as qs
from tests.test_api import fake_data  # noqa: F401  (autouse fixture: fake fundamentals, prices and macro)

client = TestClient(app)


def row(year_scale: float = 1.0, **over: float) -> qs.Row:
    r: qs.Row = {"revenue": 1100.0 * year_scale, qs.NI: 100.0, qs.CFO: 150.0, qs.GP: 440.0, qs.EBIT: 150.0, qs.TA: 1000.0,
                 qs.TL: 600.0, qs.CA: 500.0, qs.CL: 300.0, qs.EQ: 400.0, qs.LTD: 200.0, qs.RE: 400.0, qs.SHARES: 100.0}
    r.update(over)
    return r


def test_altman_z2_golden():
    # 6.56(200/1000) + 3.26(400/1000) + 6.72(150/1000) + 1.05(400/600)
    assert qs.altman_z2(row()) == pytest.approx(1.312 + 1.304 + 1.008 + 0.7)
    r = row()
    del r[qs.EQ]
    assert qs.altman_z2(r) is None


def test_piotroski_all_nine_or_nothing():
    prev2 = row()
    prev = row(**{qs.NI: 80.0, qs.CFO: 90.0, qs.GP: 380.0, qs.LTD: 250.0, qs.CA: 450.0, qs.SHARES: 105.0, "revenue": 1000.0})
    cur = row()
    assert qs.piotroski(cur, prev, prev2) == 9.0
    cur_missing = row()
    del cur_missing[qs.GP]
    assert qs.piotroski(cur_missing, prev, prev2) is None


def test_rank_puts_ties_mid_group():
    assert qs.rank([1, 2, 3, 4], 5) == 1.0
    assert qs.rank([5, 5, 5, 5], 5) == 0.5
    assert qs.rank([1, 5, 5, 9], 5) == pytest.approx(0.5)


def test_cross_section_takes_latest_consecutive_year_and_skips_financials():
    data = {"A": {2023: row(), 2024: row()}, "B": {2024: row(), 2025: row()}, "BANK": {2024: row(), 2025: row()}, "OLD": {2018: row(), 2019: row()}}
    obs = {o.entity_id: o for o in qs.cross_section(data, {"BANK": 6021})}
    assert set(obs) == {"A", "B"} and obs["B"].year == 2025


class FakeReader:
    def __init__(self, n: int) -> None:
        self.n = n

    def version(self, market: str) -> tuple[int, str | None, int]:
        return (1, "2026-11-21", self.n)

    def sic_codes(self, market: str) -> dict[str, int]:
        return {f"E{i}": 3571 if i % 2 else 7372 for i in range(self.n)}

    def facts(self, market: str, tags: list[str]) -> list[tuple[str, str, str, float]]:
        out = []
        for i in range(self.n):
            for y in (2024, 2025):
                for tag, v in row(**{qs.RE: float(i)}).items():
                    out.append((f"E{i}", "Revenues" if tag == "revenue" else tag, f"CY{y}" if tag in qs.QUALITY_TAGS[:8] else f"CY{y}Q4I", v))
        return out


def test_peer_ladder_widens_below_min_n():
    svc = QualityPeerService(FakeReader(2 * MIN_N + 10))
    q = svc.for_scores(3571, 3.0, None, None, revenue=1100.0)
    assert q.available and q.altman_z2 is not None and q.altman_z2.n >= MIN_N
    small = QualityPeerService(FakeReader(20)).for_scores(3571, 3.0, None, None)
    assert small.altman_z2 is not None and small.altman_z2.group.widened and small.altman_z2.n == 20


def test_endpoint_reports_universe_not_built():
    r = client.get("/api/companies/T/quality/peers")
    assert r.status_code == 200, r.text
    assert r.json()["available"] is False and r.json()["reason"] == "universe_not_built"
