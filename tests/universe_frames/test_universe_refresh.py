"""Universe storage, SEC frames adapter and refresh service (offline, hand-written frames fixture)."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest

from app.data.errors import EdgarUnavailable
from app.jobs import universe as cli
from app.universe import service
from app.universe.models import FrameJob
from app.universe.repository import UniverseRepository
from app.universe.sources import sec_frames
from app.universe.sources.sec_frames import SERIES, SecFramesSource, parse_frame

FIXTURE = json.loads((Path(__file__).parent / "frame_revenues_cy2023.json").read_text())
REV = FrameJob("us-gaap", "Revenues", "USD", "CY2023")
T0 = datetime(2026, 11, 21, tzinfo=timezone.utc)


class FakeSec:
    """Getter standing in for the EDGAR client: serves the fixture for Revenues CY2023, 404 for everything else."""

    def __init__(self, fail: set[str] | None = None):
        self.calls: list[str] = []
        self.fail = fail or set()

    def __call__(self, url: str) -> httpx.Response:
        self.calls.append(url)
        if any(f in url for f in self.fail):
            raise EdgarUnavailable(url)
        req = httpx.Request("GET", url)
        if url.endswith("/us-gaap/Revenues/USD/CY2023.json"):
            return httpx.Response(200, json=FIXTURE, request=req)
        return httpx.Response(404, request=req)


class OneJob(SecFramesSource):
    def __init__(self, get: FakeSec, jobs: list[FrameJob]):
        super().__init__(get)
        self._jobs = jobs

    def jobs(self, years: list[int]) -> list[FrameJob]:
        return self._jobs


def test_parse_frame_keys_by_market_and_padded_cik_and_skips_bad_rows():
    facts, entities = parse_frame(REV, FIXTURE)
    assert [f.entity_id for f in facts] == ["0000320193", "0000789019", "0001234567"]
    apple = facts[0]
    assert (apple.market, apple.source, apple.taxonomy, apple.currency) == ("US", "sec-frames", "us-gaap", "USD")
    assert apple.value == 383285000000.0 and apple.period_end == "2023-09-30" and apple.accession == "0000320193-23-000106"
    assert entities[1].name == "MICROSOFT CORPORATION" and entities[1].location == "US-WA"
    shares, _ = parse_frame(FrameJob("us-gaap", "WeightedAverageNumberOfDilutedSharesOutstanding", "shares", "CY2023"), FIXTURE)
    assert shares[0].currency is None


def test_jobs_cover_every_series_per_year_with_instant_frames_for_balance_sheet():
    jobs = SecFramesSource(FakeSec()).jobs([2022, 2023])
    assert len(jobs) == 2 * len(SERIES) == 50
    periods = {j.tag: j.period for j in jobs if j.period.startswith("CY2023")}
    assert periods["Revenues"] == "CY2023" and periods["Assets"] == "CY2023Q4I"
    assert jobs[0].key == "us-gaap/Revenues/USD/CY2022"


def test_refresh_stores_then_skips_fresh_jobs_and_force_refetches():
    get, repo = FakeSec(), UniverseRepository()
    src = OneJob(get, [REV, FrameJob("us-gaap", "Goodwill", "USD", "CY2023Q4I")])
    rep = service.refresh(src, repo, [2023], now=lambda: T0)
    assert (rep.fetched, rep.skipped, rep.failed, rep.rows) == (2, 0, 0, 3)  # Goodwill 404 -> done with 0 rows
    assert repo.counts("US") == {"facts": 3, "entities": 3, "jobs": 2}

    again = service.refresh(src, repo, [2023], now=lambda: T0 + timedelta(days=1))
    assert (again.fetched, again.skipped) == (0, 2) and len(get.calls) == 2  # idempotent: no requests

    later = service.refresh(src, repo, [2023], now=lambda: T0 + timedelta(days=8))
    assert later.fetched == 2  # older than the 7-day TTL
    forced = service.refresh(src, repo, [2023], force=True, now=lambda: T0 + timedelta(days=8))
    assert forced.fetched == 2 and repo.counts("US")["facts"] == 3  # replace, not duplicate


def test_failed_job_is_left_unmarked_and_resumes_on_next_run():
    repo = UniverseRepository()
    flaky = FakeSec(fail={"/Revenues/"})
    rep = service.refresh(OneJob(flaky, [REV]), repo, [2023], now=lambda: T0)
    assert (rep.fetched, rep.failed) == (0, 1) and repo.fetched_at("US", "sec-frames", REV) is None
    ok = service.refresh(OneJob(FakeSec(), [REV]), repo, [2023], now=lambda: T0)
    assert ok.fetched == 1 and repo.counts("US")["facts"] == 3


def test_sic_enrichment_is_kept_when_names_refresh():
    get, repo = FakeSec(), UniverseRepository()
    service.refresh(OneJob(get, [REV]), repo, [2023], now=lambda: T0)
    sics = {"0000320193": 3571, "0000789019": 7372, "0001234567": None}
    assert service.enrich_sic(repo, "US", sics.__getitem__, limit=10) == 3
    assert repo.entities_without_sic("US", 10) == []
    service.refresh(OneJob(get, [REV]), repo, [2023], force=True, now=lambda: T0)
    assert repo.entities_without_sic("US", 10) == []  # upsert kept the SIC codes


def test_default_years_are_complete_calendar_years():
    assert service.default_years(3, T0) == [2023, 2024, 2025]


def test_cli_runs_refresh_and_reports(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):
    monkeypatch.setattr(cli, "SecFramesSource", lambda: OneJob(FakeSec(), [REV]))
    assert cli.main(["--years", "1"]) == 0
    out = capsys.readouterr().out
    assert "fetched=1" in out and "'facts': 3" in out


def test_frames_url_shape():
    assert sec_frames.URL.format(taxonomy="us-gaap", tag="Assets", unit="USD", period="CY2023Q4I") == \
        "https://data.sec.gov/api/xbrl/frames/us-gaap/Assets/USD/CY2023Q4I.json"
