"""Typed configuration (#39): one pydantic-settings model read from the environment and a gitignored `.env`.

Environment variables win over `.env`. Names are kept from before this module existed (`SEC_USER_AGENT`, `DATA_DIR`,
`MOSA_*`), so existing installs, Tilt, Docker and CI keep working. `app.config` exposes the same values as module
attributes for older call sites and for tests that monkeypatch them.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MOSA_",
        env_file=(REPO_ROOT / ".env", ".env"),  # repo root first; a .env in the working directory overrides it
        env_file_encoding="utf-8",
        extra="ignore",  # .env may hold variables for other tools (Tilt, docker compose)
        populate_by_name=True,
    )

    sec_user_agent: str | None = Field(default=None, validation_alias=AliasChoices("SEC_USER_AGENT", "MOSA_SEC_USER_AGENT"),
                                       description="Name and email sent to SEC EDGAR; required for live data")
    data_dir: Path = Field(default=REPO_ROOT / "data", validation_alias=AliasChoices("DATA_DIR", "MOSA_DATA_DIR"),
                           description="cache.db, mosa.db, raw JSON and Damodaran CSVs")
    allowed_hosts: str = Field(default="localhost,127.0.0.1", description="Comma-separated Host headers the API accepts; * allows any")
    version: str = Field(default="dev", description="Stored on every snapshot; a release tag or git sha in deploys")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["text", "json"] = Field(default="text", description="json for log shippers, text for a terminal")

    @field_validator("sec_user_agent")
    @classmethod
    def _needs_email(cls, v: str | None) -> str | None:
        if v is None or not v.strip():
            return None
        if not _EMAIL.search(v):
            raise ValueError("SEC_USER_AGENT must contain a contact email, e.g. 'Mosa Jane Doe jane@example.com' (SEC fair-access policy)")
        return v.strip()

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper(cls, v: object) -> object:
        return v.upper() if isinstance(v, str) else v

    @property
    def allowed_host_list(self) -> list[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings, read once. Tests and FastAPI dependency overrides can call `get_settings.cache_clear()`."""
    return Settings()
