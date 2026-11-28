"""stdio entry point for agent clients: `python -m app.mcp_server` (SEC_USER_AGENT must be set; see docs/mcp.md)."""
from app.mcp_server.server import build_server, default_tools

if __name__ == "__main__":
    build_server(default_tools()).run("stdio")
