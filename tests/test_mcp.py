"""MCP server (#110): every tool through a real MCP client, in process and over Streamable HTTP at /mcp (offline)."""
import json
from datetime import date

import anyio
import httpx
import pytest
from mcp import Client

from app.container import build_container
from app.data.models import Bar, PriceHistory
from app.main import app
from app.mcp_server.server import build_server
from app.services.baserates import BaseRateService
from app.services.tools import ToolService
from app.universe.repository import UniverseRepository
from tests.engine.test_defaults import company
from tests.fakes import FakeMarketData

F = company(0.06, 0.2)
BARS = [Bar(date=date.fromordinal(date(2021, 1, 1).toordinal() + i), open=50, high=50, low=50, close=50 + i * 0.01,
            adj_close=50, volume=1) for i in range(1500)]
PX = PriceHistory(ticker="T", bars=BARS, last_price=60.0, last_date=BARS[-1].date, sector="Tech", industry="Software")
TOOLS = {"search", "company", "value", "reverse", "sensitivity", "montecarlo", "relative", "baserates", "stress"}


@pytest.fixture
def tools() -> ToolService:
    market = FakeMarketData(lambda t: F, lambda t: PX, tickers=[{"ticker": "T", "name": "Test Corp", "cik": "1"}])
    c = build_container(market)
    return ToolService(c.companies, c.valuation, c.tickers, c.relative, BaseRateService(UniverseRepository()))


def _call(tools: ToolService, name: str, args: dict[str, object]) -> dict:
    async def go() -> dict:
        async with Client(build_server(tools)) as cl:
            r = await cl.call_tool(name, args)
            assert not r.is_error, r.content
            return json.loads(r.content[0].text)
    return anyio.run(go)


def test_lists_the_read_only_tools(tools):
    async def go() -> None:
        async with Client(build_server(tools)) as cl:
            listed = (await cl.list_tools()).tools
            assert {t.name for t in listed} == TOOLS
            assert all(t.annotations and t.annotations.read_only_hint and not t.annotations.destructive_hint for t in listed)
    anyio.run(go)


def test_value_matches_the_service_and_applies_overrides(tools):
    c = _call(tools, "company", {"ticker": "T"})
    v = _call(tools, "value", {"ticker": "T"})
    assert v["value_per_share"] == pytest.approx(c["scenario_values"]["base"], abs=0.01)
    assert v["data_version"] and v["as_of"] and "not investment advice" in v["note"]
    hi = _call(tools, "value", {"ticker": "T", "overrides": {"ebit_margin_target": 0.30}})
    assert hi["value_per_share"] > v["value_per_share"] and hi["overrides"] == {"ebit_margin_target": 0.30}


def test_every_tool_answers_compactly(tools):
    outs = {
        "search": _call(tools, "search", {"query": "test"}),
        "reverse": _call(tools, "reverse", {"ticker": "T"}),
        "sensitivity": _call(tools, "sensitivity", {"ticker": "T", "n": 3}),
        "montecarlo": _call(tools, "montecarlo", {"ticker": "T", "n": 1000}),
        "baserates": _call(tools, "baserates", {"ticker": "T"}),
        "relative": _call(tools, "relative", {"ticker": "T"}),
        "stress": _call(tools, "stress", {"ticker": "T", "templates": ["gfc_2008", "rates_2022"]}),
    }
    assert [x["template"] for x in outs["stress"]["scenarios"]] == ["gfc_2008", "rates_2022"]
    assert all(x["value"] <= outs["stress"]["value_unstressed"] and x["sources"] for x in outs["stress"]["scenarios"])
    assert outs["reverse"]["market_implied"] and len(outs["sensitivity"]["values_per_share"]) == 3
    assert outs["montecarlo"]["draws"] == 1000 and 0 <= outs["montecarlo"]["prob_value_above_price"] <= 1
    assert outs["baserates"] == {"ticker": "T", "available": False, "reason": "universe_not_built"}
    for o in outs.values():
        assert len(json.dumps(o)) < 16000  # ~4k tokens


def test_bad_input_is_a_tool_error_not_a_crash(tools):
    async def go() -> None:
        async with Client(build_server(tools)) as cl:
            r = await cl.call_tool("value", {"ticker": "T", "overrides": {"not_a_field": 1.0}})
            assert r.is_error and "unknown assumption" in r.content[0].text
            r = await cl.call_tool("montecarlo", {"ticker": "T", "n": 10_000_000})
            assert r.is_error
    anyio.run(go)


def test_http_transport_at_mcp_is_localhost_only():
    async def go() -> None:
        async with app.router.lifespan_context(app):
            transport = httpx.ASGITransport(app=app)
            init = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
            hdr = {"accept": "application/json, text/event-stream", "content-type": "application/json"}
            async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as h:
                ok = await h.post("/mcp/", json=init, headers=hdr)
                assert ok.status_code == 200 and "mosa" in ok.text
            async with httpx.AsyncClient(transport=transport, base_url="http://evil.example") as h:
                assert (await h.post("/mcp/", json=init, headers=hdr)).status_code == 400  # TrustedHostMiddleware
    anyio.run(go)
