from dataclasses import asdict, replace

import pytest
from fastapi.testclient import TestClient

from app.engine import attribution as attr
from app.engine.dcf import value
from app.main import app
from app.repositories.snapshots import SnapshotRecord, SnapshotRepository
from app.services.rerun import CannotRerun, Current, RerunService, SnapshotNotFound
from tests.engine.test_dcf_golden import BASE, A
from tests.test_api import fake_data  # noqa: F401  (autouse fixture: fake fundamentals, prices and macro)

client = TestClient(app)


def _v(b, a) -> float:
    return float(value(b, a, reverse=False).value_per_share)


def test_golden_steps_sum_exactly_and_follow_the_fixed_order():
    then_b = BASE
    now_b = replace(BASE, revenue_ttm=BASE.revenue_ttm * 1.10, cash=BASE.cash + 500, debt=BASE.debt + 200,
                    diluted_shares=BASE.diluted_shares * 0.97)
    a_then = A(risk_free=0.04, wacc_override=None)
    market_now = A(risk_free=0.045, equity_risk_premium=0.055, wacc_override=None)
    r = attr.attribute(_v, then_b, now_b, a_then, market_now, attr.DCF_GROUPS)
    assert [s.group for s in r.steps] == ["fundamentals", "net_debt", "shares", "macro"]
    assert r.value_then == pytest.approx(_v(then_b, a_then))
    expected_now = _v(now_b, A(risk_free=0.045, equity_risk_premium=0.055, wacc_override=None))
    assert r.value_now == pytest.approx(expected_now)
    assert sum(s.delta for s in r.steps) == pytest.approx(r.value_now - r.value_then, abs=1e-12)
    d = {s.group: s.delta for s in r.steps}
    assert d["fundamentals"] > 0 and d["net_debt"] > 0 and d["shares"] > 0 and d["macro"] < 0  # higher rates lower value


def test_macro_swap_that_breaks_the_thesis_is_skipped_not_fatal():
    a_then = A(risk_free=0.04, terminal_growth=0.035, wacc_override=None)
    market_now = A(risk_free=0.03, terminal_growth=0.02, wacc_override=None)  # g 3.5% > rf 3% would be invalid
    r = attr.attribute(_v, BASE, BASE, a_then, market_now, attr.DCF_GROUPS)
    assert r.skipped == ["macro"] and r.value_now == pytest.approx(r.value_then)


def test_mos_split_is_exact():
    v_eff, p_eff = attr.mos_split(80.0, 100.0, 90.0, 120.0)
    assert v_eff + p_eff == pytest.approx(attr.mos(90.0, 120.0) - attr.mos(80.0, 100.0))
    assert v_eff > 0 and p_eff < 0
    assert attr.mos_split(None, 100.0, 90.0, 120.0) is None


class FakeData:
    def __init__(self, base, defaults=None, data_version="n15:FY2026:2026-11-21") -> None:
        self.base, self.defaults, self.dv = base, defaults or A(), data_version

    def current(self, ticker: str) -> Current:
        return Current(model="dcf", base=self.base, defaults=self.defaults, price=90.0, price_as_of="2026-11-21", data_version=self.dv)


def _snap(value_per_share: float | None = None, data_version: str = "n15:FY2025:2026-01-02", digest: dict | None = None) -> SnapshotRecord:
    a = A()
    rec = SnapshotRecord(id="s1", ticker="T", assumptions=a, assumptions_version=1, data_version=data_version, engine_version="e",
                         price=80.0, value_per_share=_v(BASE, a) if value_per_share is None else value_per_share,
                         inputs_digest=digest if digest is not None else {k: v for k, v in asdict(BASE).items() if k != "warnings"},
                         created_at="2026-01-02T00:00:00.000+00:00")
    return SnapshotRepository().add(rec)


def test_service_rerun_waterfall_model_step_and_notes():
    _snap(value_per_share=_v(BASE, A()) - 1.0, data_version="n14:FY2025:2026-01-02")  # stored under an older engine/normalizer
    now_b = replace(BASE, revenue_ttm=BASE.revenue_ttm * 1.2)
    r = RerunService(SnapshotRepository(), FakeData(now_b)).rerun("s1")
    assert r.steps[0].group == "model" and r.steps[0].delta == pytest.approx(1.0)
    assert sum(s.delta for s in r.steps) == pytest.approx(r.value_now - r.snapshot.value_per_share, abs=1e-9)
    assert any("n14 -> n15" in n for n in r.notes)
    assert r.mos_value_effect + r.mos_price_effect == pytest.approx(r.mos_now - r.mos_then)
    assert r.defaults_value_now == pytest.approx(_v(now_b, A()))


def test_service_errors():
    svc = RerunService(SnapshotRepository(), FakeData(BASE))
    with pytest.raises(SnapshotNotFound):
        svc.rerun("nope")
    _snap(digest={"revenue_ttm": 1.0})
    with pytest.raises(CannotRerun):
        svc.rerun("s1")


def test_api_rerun_on_unchanged_data_is_flat():
    a = client.get("/api/companies/T").json()["default_assumptions"]["base"]
    s = client.post("/api/companies/T/snapshots", json={"assumptions": a}).json()
    r = client.post(f"/api/snapshots/{s['id']}/rerun")
    assert r.status_code == 200
    body = r.json()
    assert body["then"]["value_per_share"] == pytest.approx(s["value_per_share"])
    assert body["now"]["value_per_share"] == pytest.approx(s["value_per_share"])
    assert all(abs(x["delta"]) < 1e-9 for x in body["steps"])
    assert body["mos_value_effect"] == pytest.approx(0) and body["mos_price_effect"] == pytest.approx(0)
    assert client.post("/api/snapshots/missing/rerun").status_code == 404
