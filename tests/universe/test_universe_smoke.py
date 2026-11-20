import csv
import importlib.util
import math
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("universe_report", ROOT / "scripts" / "universe_report.py")
ur = importlib.util.module_from_spec(spec)
sys.modules["universe_report"] = ur
spec.loader.exec_module(ur)


def _rows(**kw):
    base = {"ticker": "X", "sector": "Tech", "model": "fcff", "bear": 5.0, "base": 10.0, "bull": 15.0, "blended": 10.0, "base_over_price": 1.0,
            "tv_share": 0.6, "profitable": 1, "critical_flags": 0, "error": ""}
    return {**base, **kw}


def test_summarize_synthetic():
    rows = [_rows(ticker="A"), _rows(ticker="B", base=-1.0, bear=-2.0, bull=0.0, base_over_price="", profitable=1),
            _rows(ticker="C", base_over_price=4.0, critical_flags=1, tv_share=0.95), _rows(ticker="D", bear=20.0),
            _rows(ticker="E", model="error", error="boom"), _rows(ticker="F", model="unsupported"),
            _rows(ticker="G", base=float("nan")), _rows(ticker="H", reliability="unusable"), _rows(ticker="I", reliability="low"), *[_rows(ticker=f"S{i}", sector="Energy", base_over_price=0.3) for i in range(3)]]
    s = ur.summarize(rows)
    assert [t for t, _ in s["crashes"]] == ["E"] and s["unsupported"] == ["F"] and s["nan_inf"] == ["G"]
    assert [t for t, _ in s["neg_base_profitable"]] == ["B"]
    assert [t for t, _ in s["outliers"]] == ["S0", "S1", "S2", "C"] or {t for t, _ in s["outliers"]} == {"C", "S0", "S1", "S2"}
    assert s["order_violations"] == ["D"]
    assert s["by_sector"]["Energy"]["biased"] and not s["by_sector"]["Tech"]["biased"]
    assert s["tv_high"][0][0] == "C" and s["critical_tickers"] == ["C"]
    assert s["unusable"] == ["H"] and s["low"] == ["I"]
    assert "Failure modes" in ur.render_md(s, "2000-01-01")


def test_tickers_csv_unique():
    t = [r["ticker"] for r in csv.DictReader(open(ROOT / "tests" / "universe" / "tickers.csv"))]
    assert len(t) == len(set(t)) >= 100


@pytest.mark.skipif(os.environ.get("RUN_NETWORK") != "1", reason="live universe run; set RUN_NETWORK=1")
def test_universe_no_crash_and_ordered(monkeypatch):
    monkeypatch.undo()  # conftest's autouse tmp DATA_DIR would defeat the shared cache; DATA_DIR env is read at import by app.config
    from app import config
    monkeypatch.setattr(config, "DATA_DIR", Path(os.environ["DATA_DIR"]))
    tickers = [r["ticker"] for r in csv.DictReader(open(ROOT / "tests" / "universe" / "tickers.csv"))]
    rows = [ur.run_one(t) for t in tickers]
    s = ur.summarize(rows)
    assert not s["crashes"], s["crashes"]
    assert not s["order_violations"], s["order_violations"]
    assert not s["nan_inf"], s["nan_inf"]
