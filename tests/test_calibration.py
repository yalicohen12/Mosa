"""Calibration metrics (decile table, Brier) and the study script, on synthetic observations."""
import random
import sys
from pathlib import Path

import pytest

from app.backtest.metrics import Obs, calibration, prob_deciles

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import calibration_study  # noqa: E402


def obs(prob, excess):
    return Obs("T", "2015-12-31", "A", 1.0, prob, {1: excess})


def test_perfectly_calibrated_has_brier_of_binary_entropy_and_flat_deciles():
    rng = random.Random(1)
    data = []
    for _ in range(20000):
        p = rng.random()
        data.append(obs(p, 1.0 if rng.random() < p else -1.0))
    c = calibration(data, 1, tuple(i / 10 for i in range(11)))
    assert c["brier"] == pytest.approx(1 / 6, abs=0.01)  # E[p(1-p)] for uniform p
    assert all(abs(b["mean_prob"] - b["hit_rate"]) < 0.04 for b in c["bins"])
    assert c["skill"] > 0.3


def test_brier_exact_and_overconfident_forecast_scores_below_base_rate():
    data = [obs(1.0, -1.0), obs(1.0, 1.0), obs(0.0, -1.0), obs(0.0, 1.0)]
    c = calibration(data, 1)
    assert c["brier"] == pytest.approx(0.5)
    assert c["brier_ref"] == pytest.approx(0.25)
    assert c["skill"] == pytest.approx(-1.0)


def test_prob_deciles_fixed_buckets_and_top_edge():
    data = [obs(0.05, -0.1), obs(0.07, 0.1), obs(0.95, 0.2), obs(1.0, 0.4)]
    d = prob_deciles(data, 1)
    assert [r["decile"] for r in d] == [1, 10]
    assert d[0]["n"] == 2 and d[0]["hit_rate"] == 0.5 and d[0]["mean_excess"] == pytest.approx(0.0)
    assert d[1]["n"] == 2 and d[1]["hit_rate"] == 1.0 and d[1]["median_excess"] == pytest.approx(0.3)


def test_prob_deciles_equal_count_and_missing_values_skipped():
    data = [obs(i / 100, i / 100 - 0.5) for i in range(100)] + [obs(None, 1.0), obs(0.5, None)]
    d = prob_deciles(data, 1, equal_count=True)
    assert [r["n"] for r in d] == [10] * 10
    assert d[0]["hi"] == pytest.approx(0.09) and d[9]["lo"] == pytest.approx(0.90)
    assert d[0]["hit_rate"] == 0.0 and d[9]["hit_rate"] == 1.0


def test_script_writes_markdown_and_svg_and_keeps_findings(tmp_path):
    csv_p = tmp_path / "run.csv"
    rows = ["ticker,asof,sector,ratio_base,prob_above_price,excess_1y,excess_3y,excess_5y"]
    rows += [f"T{i},2015-12-31,A,1.2,{i / 50:.3f},{(-1) ** i * 0.1},{(-1) ** i * 0.2},," for i in range(51)]
    csv_p.write_text("\n".join(rows))
    out = tmp_path / "cal.md"
    assert calibration_study.main([str(csv_p), "--out", str(out)]) == 0
    assert (tmp_path / "calibration-run.svg").read_text().startswith("<svg")
    text = out.read_text()
    assert "| 1y | 51 |" in text and "5y" in text
    out.write_text(text.replace("(write after running)", "KEEP ME"))
    calibration_study.main([str(csv_p), "--out", str(out)])
    assert "KEEP ME" in out.read_text()
