"""Mosa as an MCP server (ADR 025, #110): the same valuations the web app shows, as read-only tools for agents.

Run over stdio with `python -m app.mcp_server` (what agent clients launch), or reach it over Streamable HTTP at
`/mcp` on the running API, which is localhost-only like the rest of Mosa (ADR 012). Every tool is a thin call into
ToolService; no valuation logic lives here."""
from collections.abc import Callable
from typing import Literal, TypeVar

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import ValidationError

from app.core.errors import DomainError
from app.data.errors import DataError
from app.engine.stress import StressId
from app.services.tools import Json, Scenario, ToolService

T = TypeVar("T")


def _run(call: Callable[[], T]) -> T:
    """Expected failures (bad input, unsupported company, data source down) reach the agent as readable tool errors;
    anything else stays a crash whose text the SDK keeps on the server."""
    try:
        return call()
    except DomainError as e:
        raise ToolError(f"{e.code}: {e.message}") from e
    except DataError as e:
        raise ToolError(f"{getattr(e, 'code', 'data_error')}: {e}") from e
    except ValidationError as e:
        raise ToolError(f"invalid assumptions: {e.errors(include_url=False)[:3]}") from e

INSTRUCTIONS = (
    "Mosa values US-listed companies from SEC filings: scenario DCF (residual income for banks and other financials), "
    "reverse DCF, sensitivity, Monte Carlo, relative multiples and industry base rates. Start with `company` for a "
    "ticker, then `value` (optionally with assumption overrides as decimals, e.g. {\"revenue_growth_y1\": 0.08}). "
    "Money is USD per share unless a key ends in _musd; rates are decimals. Outputs are research aids, not investment advice."
)
READ = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
FETCH = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True)
Axis = Literal["wacc", "terminal_growth", "revenue_growth_y1", "ebit_margin_target", "exit_ebitda_multiple"]


def build_server(tools: ToolService) -> MCPServer:
    mcp = MCPServer("mosa", title="Mosa valuation", instructions=INSTRUCTIONS, version="1")

    @mcp.tool(annotations=READ)
    def search(query: str, limit: int = 10) -> list[dict[str, str]]:
        """Find tickers by symbol or company name."""
        return _run(lambda: tools.search(query, limit))

    @mcp.tool(annotations=FETCH)
    def company(ticker: str) -> Json:
        """Company summary: price, bear/base/bull values, key default assumptions, data warnings and data version."""
        return _run(lambda: tools.company(ticker))

    @mcp.tool(annotations=FETCH)
    def value(ticker: str, scenario: Scenario = "base", overrides: dict[str, float] | None = None) -> Json:
        """Value per share, upside and margin of safety for a scenario, with optional assumption overrides
        (field names as in `company`'s default_base_assumptions, decimals)."""
        return _run(lambda: tools.value(ticker, scenario, overrides))

    @mcp.tool(annotations=FETCH)
    def reverse(ticker: str, scenario: Scenario = "base", overrides: dict[str, float] | None = None) -> Json:
        """What the current price implies for growth, margin, discount rate and terminal growth, one at a time."""
        return _run(lambda: tools.reverse(ticker, scenario, overrides))

    @mcp.tool(annotations=FETCH)
    def sensitivity(ticker: str, x: Axis = "wacc", y: Axis = "terminal_growth", step_x: float = 0.005,
                    step_y: float = 0.0025, n: int = 5, scenario: Scenario = "base") -> Json:
        """Value per share over a grid of two assumptions (n x n, n odd, 3 to 15) centred on the scenario."""
        return _run(lambda: tools.sensitivity(ticker, x, y, step_x, step_y, n, scenario))

    @mcp.tool(annotations=FETCH)
    def montecarlo(ticker: str, n: int = 5000, seed: int = 42, scenario: Scenario = "base",
                   overrides: dict[str, float] | None = None) -> Json:
        """Distribution of value under uncertain inputs: percentiles, P(value > price) and the main drivers."""
        return _run(lambda: tools.montecarlo(ticker, n, seed, scenario, overrides))

    @mcp.tool(annotations=FETCH)
    def relative(ticker: str, dcf_weight: float = 0.5) -> Json:
        """Peer-multiple valuation: implied ranges per multiple (football field) and a DCF/multiples blend."""
        return _run(lambda: tools.relative(ticker, dcf_weight))

    @mcp.tool(annotations=FETCH)
    def baserates(ticker: str) -> Json:
        """How often companies of the same size and industry achieved given growth, margins and capex (outside view)."""
        return _run(lambda: tools.baserates(ticker))

    @mcp.tool(annotations=FETCH)
    def stress(ticker: str, templates: list[StressId] | None = None, scenario: Scenario = "base",
               overrides: dict[str, float] | None = None) -> Json:
        """Value under historical stress episodes: gfc_2008, rates_2022, covid_2020 (default: all). Each replays the episode's
        market shocks (ERP, credit spread, risk-free) and the company's own revenue and margin hit from its filings; DCF only."""
        return _run(lambda: tools.stress(ticker, templates, scenario, overrides))

    return mcp


def default_tools() -> ToolService:
    """Wire ToolService from the process-wide container (same caches as the HTTP API when mounted in it)."""
    from app.api.baserates import baserate_service
    from app.container import get_container
    c = get_container()
    return ToolService(c.companies, c.valuation, c.tickers, c.relative, baserate_service())
