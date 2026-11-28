"""Typed settings (#39): env names kept, .env read, SEC identity validated."""
from pathlib import Path

import pytest
from pydantic import ValidationError

from app import config
from app.core.settings import Settings

_KEYS = ("SEC_USER_AGENT", "MOSA_SEC_USER_AGENT", "DATA_DIR", "MOSA_DATA_DIR", "MOSA_ALLOWED_HOSTS", "MOSA_LOG_LEVEL", "MOSA_VERSION")


def _settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, env_file: str = "", **env: str) -> Settings:
    for k in _KEYS:
        monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    f = tmp_path / "settings.env"
    f.write_text(env_file)
    return Settings(_env_file=f)  # type: ignore[call-arg]


def test_legacy_names_and_defaults(monkeypatch, tmp_path):
    s = _settings(monkeypatch, tmp_path, SEC_USER_AGENT="Mosa Jane jane@example.com", DATA_DIR=str(tmp_path / "d"),
                  MOSA_ALLOWED_HOSTS="localhost, example.org", MOSA_LOG_LEVEL="debug")
    assert s.sec_user_agent == "Mosa Jane jane@example.com"
    assert s.data_dir == tmp_path / "d"
    assert s.allowed_host_list == ["localhost", "example.org"]
    assert s.log_level == "DEBUG" and s.log_format == "text" and s.version == "dev"


def test_env_file_is_read_and_environment_wins(monkeypatch, tmp_path):
    s = _settings(monkeypatch, tmp_path, env_file='SEC_USER_AGENT="From File a@b.co"\nMOSA_VERSION=v1\n')
    assert s.sec_user_agent == "From File a@b.co" and s.version == "v1"
    s = _settings(monkeypatch, tmp_path, env_file='SEC_USER_AGENT="From File a@b.co"\n', SEC_USER_AGENT="From Env c@d.io")
    assert s.sec_user_agent == "From Env c@d.io"


def test_sec_user_agent_needs_an_email(monkeypatch, tmp_path):
    with pytest.raises(ValidationError, match="contact email"):
        _settings(monkeypatch, tmp_path, SEC_USER_AGENT="just-a-name")
    assert _settings(monkeypatch, tmp_path).sec_user_agent is None  # unset is allowed: cached data and fixtures still work


def test_config_sec_user_agent_errors_are_clear(monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "no email here")
    with pytest.raises(RuntimeError, match="contact email"):
        config.sec_user_agent()
    assert not config.sec_user_agent_configured()
    monkeypatch.setenv("SEC_USER_AGENT", "Mosa Jane jane@example.com")
    assert config.sec_user_agent() == "Mosa Jane jane@example.com" and config.sec_user_agent_configured()
