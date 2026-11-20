import pytest


@pytest.fixture(autouse=True)
def _tmp_data(tmp_path, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setenv("SEC_USER_AGENT", "valuations-test test@example.com")
