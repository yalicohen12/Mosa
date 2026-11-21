"""Peer overrides live in mosa.db (#40/#44); a legacy DATA_DIR/peers.json is imported once."""
import json

from app import config
from app.repositories.peers import PeerOverrideRepository


def test_roundtrip_and_reset():
    r = PeerOverrideRepository()
    assert r.get("AAPL") is None
    r.set("aapl", ["MSFT", "GOOGL"])
    assert r.get("AAPL") == ["MSFT", "GOOGL"]
    r.set("AAPL", ["NVDA"])
    assert r.get("aapl") == ["NVDA"]
    r.set("AAPL", None)
    assert r.get("AAPL") is None


def test_legacy_json_imported_once_and_table_wins():
    r = PeerOverrideRepository()
    r.set("MSFT", ["ORCL"])  # already in the table: the legacy value must not overwrite it
    legacy = config.DATA_DIR / "peers.json"
    legacy.write_text(json.dumps({"aapl": ["MSFT", "GOOGL"], "MSFT": ["AAPL"], "EMPTY": []}))
    assert r.get("AAPL") == ["MSFT", "GOOGL"]
    assert r.get("MSFT") == ["ORCL"] and r.get("EMPTY") is None
    assert not legacy.exists() and (config.DATA_DIR / "peers.json.imported").exists()
    r.set("AAPL", None)
    assert r.get("AAPL") is None  # the renamed file is never re-imported


def test_unreadable_legacy_file_is_left_alone():
    legacy = config.DATA_DIR / "peers.json"
    legacy.write_text("{not json")
    assert PeerOverrideRepository().get("AAPL") is None and legacy.exists()
