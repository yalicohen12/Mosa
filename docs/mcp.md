# Mosa for agents (MCP)

Mosa runs as an [MCP](https://modelcontextprotocol.io) server, so an agent client can value a company with the same engine and data as the web app. Design: ADR 025.

## Tools
All tools are read-only. Money is USD per share unless a key ends in `_musd`; rates are decimals. Every answer carries `as_of`, `data_version` and a not-investment-advice note.

| Tool | Arguments | Returns |
|---|---|---|
| `search` | `query`, `limit` | Matching tickers and names |
| `company` | `ticker` | Price, bear/base/bull values, key default assumptions, data warnings |
| `value` | `ticker`, `scenario` (bear/base/bull), `overrides` | Value per share, upside, margin of safety, WACC, terminal share of EV |
| `reverse` | `ticker`, `scenario`, `overrides` | What the price implies for growth, margin, WACC and terminal growth |
| `sensitivity` | `ticker`, `x`, `y`, `step_x`, `step_y`, `n` | Value over an n x n grid of two assumptions |
| `montecarlo` | `ticker`, `n` (500–20,000), `seed`, `scenario`, `overrides` | Percentiles, P(value > price), main drivers |
| `relative` | `ticker`, `dcf_weight` | Peer-multiple ranges (football field) and the DCF/multiples blend |
| `baserates` | `ticker` | Industry and size base rates for growth, margins and capex |
| `stress` | `ticker`, `templates?`, `scenario?`, `overrides?` | Value under 2008 / 2022-rates / 2020 episodes: market shocks plus the company's own revenue and margin hit, with Monte Carlo odds (docs/models/stress.md) |

`overrides` uses the field names in `company`'s `default_base_assumptions`, for example `{"revenue_growth_y1": 0.08, "ebit_margin_target": 0.30}`.

## stdio (local agent clients)
Add Mosa to your client's MCP server config (adjust the paths):

```json
{
  "mcpServers": {
    "mosa": {
      "command": "/path/to/Mosa/.venv/bin/python",
      "args": ["-m", "app.mcp_server"],
      "cwd": "/path/to/Mosa",
      "env": { "SEC_USER_AGENT": "Mosa your-name you@example.com" }
    }
  }
}
```

## Streamable HTTP
While the API runs (`manifests/dev.sh` or `uvicorn app.main:app`), the same tools are served at `http://localhost:8000/mcp/`. Like the rest of Mosa it accepts only localhost Host headers and has no authentication (ADR 012); don't expose it to a network.
