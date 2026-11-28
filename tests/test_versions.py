"""#45: data-version key, the company ETag, and stored assumptions that survive schema bumps."""
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.engine.assumption_upgrades import UnknownAssumptionsVersion, upgrade
from app.engine.schemas import ASSUMPTIONS_VERSION, Assumptions
from app.main import app
from app.repositories.snapshots import SnapshotRecord, SnapshotRepository
from tests.test_api import fake_data  # noqa: F401  (autouse fixture: fake fundamentals, prices and macro)

client = TestClient(app)
GOLDEN = Path(__file__).parent / "golden" / "assumptions_v1.json"


def test_golden_v1_assumptions_still_load():
    # written by schema version 1; must validate after every future bump (add an UPGRADES step when it breaks)
    raw = json.loads(GOLDEN.read_text())
    a = Assumptions.model_validate(upgrade(raw, 1))
    assert a.growth_path == [0.2, 0.15, 0.1, 0.05, 0.03] and a.wacc_override == 0.10


def test_upgrade_steps_apply_in_order_and_refuse_unknown_versions():
    steps = {1: lambda d: {**{k: v for k, v in d.items() if k != "old"}, "new": d["old"]}, 2: lambda d: {**d, "new": d["new"] * 2}}
    assert upgrade({"old": 3}, 1, target=3, steps=steps) == {"new": 6}
    assert upgrade({"x": 1}, 3, target=3, steps=steps) == {"x": 1}
    with pytest.raises(UnknownAssumptionsVersion, match="newer"):
        upgrade({}, ASSUMPTIONS_VERSION + 1)
    with pytest.raises(UnknownAssumptionsVersion, match="no upgrade step"):
        upgrade({}, 1, target=2, steps={})


def test_snapshot_rows_go_through_the_upgrade_path(monkeypatch):
    calls = []
    import app.repositories.snapshots as repo_mod
    real = repo_mod.upgrade
    monkeypatch.setattr(repo_mod, "upgrade", lambda raw, v: calls.append(v) or real(raw, v))
    repo = SnapshotRepository()
    a = Assumptions.model_validate(json.loads(GOLDEN.read_text()))
    rec = SnapshotRecord(id="s1", ticker="T", kind="manual", label=None, note=None, assumptions=a, assumptions_version=1,
                         data_version="n1:x:2026-01-01:-", engine_version="t", price=10.0, price_as_of="2026-01-01",
                         value_per_share=12.0, inputs_digest={}, created_at="2026-01-01T00:00:00Z")
    repo.add(rec)
    got = repo.get("s1")
    assert got is not None and got.assumptions == a and calls == [1]


def test_company_data_version_key_and_etag():
    r = client.get("/api/companies/T")
    assert r.status_code == 200
    dv = r.json()["data_version"]
    assert dv["key"].startswith(f"n{dv['normalizer']}:") and dv["key"].endswith(":-")  # no macro in this fake: no rf date
    tag = r.headers["etag"]
    assert tag.startswith('W/"') and r.headers["cache-control"] == "no-cache"
    again = client.get("/api/companies/T", headers={"If-None-Match": tag})
    assert again.status_code == 304 and again.content == b"" and again.headers["etag"] == tag
    assert client.get("/api/companies/T", headers={"If-None-Match": 'W/"other"'}).status_code == 200
