import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.repositories.settings import SettingsRepository
from app.services.settings import DEFAULT_THRESHOLDS, VERDICT_KEY, SettingsService

client = TestClient(app)


def test_defaults_until_set_then_persisted_and_reset():
    r = client.get("/api/settings/verdict").json()
    assert (r["mos_undervalued"], r["mos_overvalued"], r["is_default"]) == (0.2, -0.2, True)
    r = client.put("/api/settings/verdict", json={"mos_undervalued": 0.3, "mos_overvalued": -0.1}).json()
    assert (r["mos_undervalued"], r["mos_overvalued"], r["is_default"]) == (0.3, -0.1, False)
    assert client.get("/api/settings/verdict").json()["mos_undervalued"] == 0.3
    r = client.delete("/api/settings/verdict").json()
    assert (r["mos_undervalued"], r["is_default"]) == (0.2, True)


@pytest.mark.parametrize("body", [
    {"mos_undervalued": 0.0, "mos_overvalued": 0.0},     # empty Fair band
    {"mos_undervalued": 0.95, "mos_overvalued": -0.2},   # above the 90% cap
    {"mos_undervalued": 0.2, "mos_overvalued": 0.1},     # overvalued threshold must not be positive
    {"mos_undervalued": 0.2, "mos_overvalued": -0.2, "buy_below": 1},  # unknown field
])
def test_invalid_thresholds_are_rejected(body):
    assert client.put("/api/settings/verdict", json=body).status_code == 422


def test_stored_value_that_no_longer_validates_falls_back_to_defaults():
    repo = SettingsRepository()
    repo.put("local", VERDICT_KEY, {"mos_undervalued": "x"}, "2026-11-21")
    t, is_default = SettingsService(repo).thresholds()
    assert t == DEFAULT_THRESHOLDS and is_default
