"""
Runs the MCP server on its own, over stdio, for desktop MCP clients (Claude Desktop, Cursor...).
It reads AI/.env and needs Qdrant running with the recipes ingested (no Groq key needed: no LLM inside).

    python -m ai.mcp_server          (from the AI folder)

Logs go to stderr: stdout carries the MCP messages.
"""
import logging
import sys

from ai.config import get_settings
from ai.factory import build_components
from ai.mcp_server.server import create_mcp_server

logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

if __name__ == "__main__":
    components = None

    def get_components():
        global components
        if components is None:  # built on the first tool call, inside the server's event loop
            components = build_components(get_settings())
        return components

    create_mcp_server(get_components).run("stdio")
