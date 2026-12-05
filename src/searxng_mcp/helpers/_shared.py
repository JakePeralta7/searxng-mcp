"""Small helpers shared by the domain modules."""

from __future__ import annotations

from typing import Any

from searxng_mcp.client import Client, get_object


def one(
    client: Client,
    path: str,
    *,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fetch a single JSON object."""
    return get_object(client, path, params=params)


__all__ = ["one"]
