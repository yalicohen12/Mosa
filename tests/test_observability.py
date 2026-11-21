"""Observability (#43): request IDs, Server-Timing, readiness, upstream log lines, no emails in logs."""
import json
import logging
import os
from datetime import date

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core import observability as obs
from app.core import ratelimit
from app.data.models import Bar, PriceHistory
from app.main import app
from tests.engine.test_defaults import company
from tests.fakes import FakeMarketData, injected

client = TestClient(app)


@pytest.fixture
def market():
    bars = [Bar(date=date.fromordinal(date(2021, 1, 1).toordinal() + i), open=50, high=50, low=50, close=50, adj_close=50, volume=1)
            for i in range(800)]
    px = PriceHistory(ticker="T", bars=bars, last_price=60.0, last_date=bars[-1].date, sector="Tech", industry="Software")
    m = FakeMarketData(lambda t: company(0.06, 0.2), lambda t: px)
    with injected(app, m):
        yield m


def _timing(r: httpx.Response) -> dict[str, str]:
    return {p.split(";")[0].strip(): p for p in r.headers["server-timing"].split(",")}


def test_every_response_has_request_id_and_server_timing():
    for r in (client.get("/api/health"), client.get("/api/nope"), client.get("/api/health", headers={"host": "evil.example"})):
        assert len(r.headers["x-request-id"]) == 32
        assert "app" in _timing(r)


def test_safe_incoming_request_id_is_echoed_and_unsafe_one_replaced():
    assert client.get("/api/health", headers={"x-request-id": "abc-123"}).headers["x-request-id"] == "abc-123"
    bad = client.get("/api/health", headers={"x-request-id": "x\r\nSet-Cookie: a=b"}).headers["x-request-id"]
    assert bad != "x" and len(bad) == 32 and "\n" not in bad


def test_valuation_reports_cache_and_engine_phases(market):
    c = client.get("/api/companies/T")
    t = _timing(c)
    assert 'desc="company_context miss"' in t["cache"]
    a = c.json()["default_assumptions"]["base"]
    t = _timing(client.post("/api/companies/T/valuation", json={"assumptions": a}))
    assert 'desc="company_context hit"' in t["cache"] and "engine" in t


def test_ready_ok_and_503_with_reasons_when_data_dir_is_read_only(tmp_path, monkeypatch):
    from app import config
    from app.core import db
    db.init()  # what startup does (TestClient without a context manager skips the lifespan)
    r = client.get("/api/ready")
    assert r.status_code == 200 and r.json()["ready"] is True
    names = {c["name"]: c for c in r.json()["checks"]}
    assert names["data_dir"]["ok"] and names["database"]["ok"] and not names["sec_identity"]["required"]
    if os.geteuid() == 0:
        pytest.skip("root ignores directory permissions")
    ro = tmp_path / "ro"
    ro.mkdir()
    ro.chmod(0o500)
    monkeypatch.setattr(config, "DATA_DIR", ro)
    try:
        r = client.get("/api/ready")
    finally:
        ro.chmod(0o700)
    assert r.status_code == 503 and r.json()["ready"] is False
    bad = {c["name"]: c for c in r.json()["checks"] if not c["ok"]}
    assert "not writable" in bad["data_dir"]["detail"] and "unapplied migrations" in bad["database"]["detail"]


def test_upstream_calls_are_logged_with_status_and_duration(caplog):
    bucket = ratelimit.TokenBucket("test-up", rate=100, burst=10)
    resp = httpx.Response(200, content=b"x" * 42)
    with caplog.at_level(logging.INFO, logger="mosa.upstream"):
        ratelimit.call_with_backoff(bucket, lambda: resp)
    rec = next(r for r in caplog.records if r.name == "mosa.upstream")
    assert rec.source == "test-up" and rec.status == 200 and rec.bytes == 42 and rec.ms >= 0  # type: ignore[attr-defined]


def test_no_emails_in_logs(capsys):
    obs.configure_logging("INFO", "json")
    try:
        lg = logging.getLogger("mosa.test")
        lg.info("ua is %s", "Mosa Jane jane.doe@example.com", extra={"ua": "Mosa Jane jane.doe@example.com"})
        try:
            raise RuntimeError("bad ua Mosa Jane jane.doe@example.com")
        except RuntimeError:
            lg.exception("failed")
    finally:
        obs.configure_logging("INFO", "text")
    err = capsys.readouterr().err
    assert "@example.com" not in err and "[email]" in err
    first = json.loads(err.splitlines()[0])
    assert first["msg"] == "ua is Mosa Jane [email]" and first["ua"] == "Mosa Jane [email]" and first["level"] == "INFO"
