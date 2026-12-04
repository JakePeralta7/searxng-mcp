"""Small helpers shared by the domain modules."""

from __future__ import annotations

from typing import Any

from searxng_mcp.client import Client, get_json, get_object


def one(
    client: Client,
    path: str,
    *,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fetch a single JSON object."""
    return get_object(client, path, params=params)


def many(
    client: Client,
    path: str,
    *,
    params: dict[str, Any] | None = None,
) -> list[Any]:
    """Fetch a JSON array."""
    payload = get_json(client, path, params=params)
    if not isinstance(payload, list):
        raise ValueError(
            f"SearXNG returned an unexpected response for {path}: expected a JSON array"
        )
    return payload


__all__ = ["many", "one"]
