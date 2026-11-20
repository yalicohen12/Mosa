import os

import pytest

os.environ.setdefault("MOSA_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver")  # TestClient sends Host: testserver


@pytest.fixture(autouse=True)
def _tmp_data(tmp_path, monkeypatch):
    from app import config
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setenv("SEC_USER_AGENT", "valuations-test test@example.com")
