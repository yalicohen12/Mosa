"""`mosa` CLI (#111): commands over the tool service, JSON shapes and exit codes (offline, fake company T)."""
import json

import pytest

from app import cli
from app.data.errors import TickerNotFound
from app.engine.schemas import ValuationResult
from app.services.tools import ToolService
from tests.test_mcp import tools  # noqa: F401  (fixture)


def _run(capsys, tools: ToolService, *argv: str) -> tuple[int, str, str]:
    code = cli.main(list(argv), tools=tools)
    out = capsys.readouterr()
    return code, out.out, out.err


def test_value_json_is_the_full_engine_result(capsys, tools):
    code, out, _ = _run(capsys, tools, "value", "T", "--json")
    assert code == 0
    r = ValuationResult.model_validate_json(out)
    assert r.value_per_share > 0 and r.reverse


def test_set_overrides_accept_decimals_and_percent(capsys, tools):
    base = json.loads(_run(capsys, tools, "value", "T", "--json")[1])["value_per_share"]
    hi = json.loads(_run(capsys, tools, "value", "T", "--json", "--set", "ebit_margin_target=30%")[1])["value_per_share"]
    same = json.loads(_run(capsys, tools, "value", "T", "--json", "--set", "ebit_margin_target=0.30")[1])["value_per_share"]
    assert hi > base and hi == pytest.approx(same)


def test_human_output_and_other_commands(capsys, tools):
    code, out, _ = _run(capsys, tools, "value", "T")
    assert code == 0 and "value_per_share:" in out and "not investment advice" in out
    for argv in (["company", "T"], ["reverse", "T"], ["sensitivity", "T", "--n", "3"], ["mc", "T", "--n", "1000", "--json"],
                 ["relative", "T"], ["baserates", "T"], ["search", "test"], ["stress", "T", "--template", "covid_2020"]):
        assert _run(capsys, tools, *argv)[0] == 0, argv


def test_export_writes_assumptions_result_and_version(capsys, tools, tmp_path):
    f = tmp_path / "t.json"
    assert _run(capsys, tools, "export", "T", "--out", str(f))[0] == 0
    d = json.loads(f.read_text())
    assert d["mosa_export"] == 1 and d["data_version"] and d["assumptions"]["ebit_margin_target"]
    assert ValuationResult.model_validate(d["result"]).ticker


def test_exit_codes(capsys, tools, monkeypatch):
    code, _, err = _run(capsys, tools, "value", "T", "--set", "nope=1")
    assert code == cli.BAD_INPUT and "unknown assumption" in err
    assert _run(capsys, tools, "value", "T", "--set", "ebit_margin_target")[0] == cli.BAD_INPUT
    assert _run(capsys, tools, "mc", "T", "--n", "10")[0] == cli.BAD_INPUT

    def missing(t: str) -> None:
        raise TickerNotFound(t)
    monkeypatch.setattr(tools, "company", missing)
    assert _run(capsys, tools, "company", "NOPE")[0] == cli.UNAVAILABLE
