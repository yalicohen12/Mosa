"""Base-rate service and API (offline, synthetic universe)."""
import pytest
from fastapi.testclient import TestClient

from app.api import baserates as api
from app.main import app
from app.services.baserates import MIN_N, BaseRateService
from app.universe.repository import UniverseRepository
from tests.test_api import fake_data  # noqa: F401  (autouse: fake company T)
from tests.universe_frames.test_baserates import _fact, _seed

client = TestClient(app)


def _universe(n_sw: int = 40, n_other: int = 40) -> UniverseRepository:
    """n_sw software companies (SIC 7372) and n_other retailers (SIC 5311), all ~$5B revenue in 2019, growing to 2024."""
    repo = UniverseRepository()
    rows = []
    for i in range(n_sw):
        g = 0.01 * i  # 0%..39% a year
        rows += [_fact(f"S{i}", "Revenues", 2019 + y, 5e9 * (1 + g) ** y) for y in range(6)]
        rows += [_fact(f"S{i}", "OperatingIncomeLoss", 2019, 5e9 * 0.01 * i)]
    for i in range(n_other):
        rows += [_fact(f"R{i}", "Revenues", 2019 + y, 5e9) for y in range(6)]
        rows += [_fact(f"R{i}", "OperatingIncomeLoss", 2019, 5e9 * 0.03)]
    _seed(repo, rows, {**{f"S{i}": 7372 for i in range(n_sw)}, **{f"R{i}": 5311 for i in range(n_other)}})
    return repo


@pytest.fixture
def svc():
    s = BaseRateService(UniverseRepository(), rebuild_after_s=0.0)
    app.dependency_overrides[api.baserate_service] = lambda: s
    yield s
    app.dependency_overrides.clear()


def test_no_universe_is_a_clean_unavailable_state(svc):
    assert client.get("/api/baserates?metric=ebit_margin").json() == {
        "available": False, "reason": "universe_not_built", "as_of": None, "note": api.NOTE, "rate": None}
    r = svc.for_company(5e9, 7372)
    assert not r.available and r.reason == "universe_not_built"


def test_company_uses_size_and_industry_then_widens_when_thin(svc):
    _universe()
    r = svc.for_company(5e9, 7372)
    assert r.available and r.bucket == "1B-10B" and r.sic2 == 73
    m = r.rates["ebit_margin"]
    assert m.group.sic2 == 73 and not m.group.widened and m.summary.n == 40
    assert m.summary.quantiles is not None and len(m.summary.quantiles) == 99
    assert m.summary.percentiles is not None and m.summary.percentiles["p50"] == pytest.approx(0.195)
    # retailers: 40 company-years of 0% one-year growth, from five start years each, so plenty of observations
    assert svc.for_company(5e9, 5311).rates["rev_cagr_1y"].summary.percentiles["p50"] == pytest.approx(0.0)
    # an industry with no peers falls back to the size bucket, then says it widened
    w = svc.for_company(5e9, 2834).rates["ebit_margin"]
    assert w.group.sic2 is None and w.group.bucket == "1B-10B" and w.group.widened and w.summary.n == 80
    # a company too large for any peer bucket falls back to all US filers
    big = svc.for_company(500e9, 7372).rates["ebit_margin"]
    assert big.group.bucket is None and big.group.sic2 is None and big.group.widened


def test_small_sample_reports_n_without_percentiles(svc):
    _universe(n_sw=5, n_other=5)
    m = svc.for_company(5e9, 7372).rates["ebit_margin"]  # 10 observations in total, below MIN_N even fully widened
    assert m.summary.n == 10 < MIN_N and m.summary.percentiles is None and m.summary.quantiles is None


def test_cache_rebuilds_when_the_universe_changes(svc):
    _universe(n_sw=5, n_other=5)
    assert svc.query("ebit_margin")[0].summary.n == 10
    _universe()  # a refresh adds companies (new fetch time and SIC count -> new version)
    assert svc.query("ebit_margin")[0].summary.n == 80


def test_api_query_and_company_endpoint(svc):
    _universe()
    r = client.get("/api/baserates", params={"metric": "rev_cagr_5y", "bucket": "1B-10B", "sic2": 73}).json()
    assert r["available"] and r["rate"]["n"] == 40 and r["rate"]["group"]["label"] == "US filers with $1B-$10B revenue in SIC 73xx"
    assert r["rate"]["percentiles"]["p50"] == pytest.approx(0.195)
    assert client.get("/api/baserates", params={"metric": "pe"}).status_code == 422
    assert client.get("/api/baserates", params={"metric": "ebit_margin", "bucket": "huge"}).status_code == 422
    c = client.get("/api/companies/T/baserates").json()  # fake company T: no SIC, small revenue
    assert c["available"] and set(c["metrics"]) == {"rev_cagr_1y", "rev_cagr_5y", "ebit_margin", "capex_pct_rev"}
    assert c["metrics"]["ebit_margin"]["min_n"] == MIN_N


def test_sic_only_changes_rebuild_at_most_once_per_interval():
    now = [0.0]
    s = BaseRateService(UniverseRepository(), rebuild_after_s=60.0, clock=lambda: now[0])
    _universe(n_sw=5, n_other=5)
    assert s.query("ebit_margin")[0].summary.n == 10
    _universe()  # same fetch job, more SIC codes: a background SIC fill, not a refresh
    now[0] = 30.0
    assert s.query("ebit_margin")[0].summary.n == 10  # within the interval: keep serving the current panel
    now[0] = 61.0
    assert s.query("ebit_margin")[0].summary.n == 80
