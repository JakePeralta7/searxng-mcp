"""Domain modules; importing this package registers every tool.

Every searxng-mcp tool is read-only, so there is no separate write-registration
step.
"""

from __future__ import annotations

from searxng_mcp.helpers import discovery, search

_MODULES = (discovery, search)

__all__ = ["discovery", "search"]
