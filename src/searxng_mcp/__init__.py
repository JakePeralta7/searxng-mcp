"""searxng-mcp: an MCP server (stdio) for the SearXNG API."""

from __future__ import annotations

from searxng_mcp._version import __version__
from searxng_mcp.server import main

__all__ = ["__version__", "main"]
