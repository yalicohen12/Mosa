from datetime import timedelta

import pytest

from app import config
from app.data import cache
from app.data.models import BalanceSheet, Fundamentals


def test_schema_idempotent_and_freshness():
    cache.db(); cache.db()
    assert cache.get_raw("x:1") is None and not cache.is_fresh("x:1", timedelta(days=1))
    cache.put_raw("x:1", b"{}")
    assert cache.get_raw("x:1") == b"{}" and cache.is_fresh("x:1", timedelta(days=1))
    assert not cache.is_fresh("x:1", timedelta(seconds=-1))


def test_models_roundtrip_and_none_not_zero():
    b = BalanceSheet(debt_current=None, debt_noncurrent=None)
    assert b.total_debt is None and b.cash_and_investments is None
    assert BalanceSheet(debt_current=1, debt_noncurrent=2).total_debt == 3
    f = Fundamentals(ticker="A", cik=1, latest_filing="2026-01-01", as_of="2026-01-02T00:00:00")
    assert Fundamentals.model_validate_json(f.model_dump_json()) == f


def test_sec_user_agent_required(monkeypatch):
    from app.core.settings import Settings
    monkeypatch.delenv("SEC_USER_AGENT")
    monkeypatch.setattr(config, "get_settings", lambda: Settings(_env_file=None))  # ignore a developer's real .env
    with pytest.raises(RuntimeError, match="SEC_USER_AGENT"):
        config.sec_user_agent()
