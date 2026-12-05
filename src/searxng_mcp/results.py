"""Typed result envelopes returned by the tool helpers.

Returning TypedDicts instead of ``dict[str, Any]`` lets the MCP SDK publish a
real ``outputSchema`` and validate ``structuredContent``.
"""

from __future__ import annotations

from typing import Any, TypedDict


class SearchResult(TypedDict):
    """Envelope for a SearXNG search response."""

    query: str
    page: int
    results: list[dict[str, Any]]
    answers: list[dict[str, Any]]
    infoboxes: list[dict[str, Any]]
    suggestions: list[str]
    corrections: list[str]
    unresponsive_engines: list[list[str]]
    number_of_results: int
    returned_count: int
    query_id: str


class AutocompleteResult(TypedDict):
    """Envelope for the autocomplete endpoint."""

    query: str
    suggestions: list[str]
    query_id: str


class CategoriesResult(TypedDict):
    """Envelope for the category discovery tool."""

    categories: list[str]
    count: int
    query_id: str


class EnginesResult(TypedDict):
    """Envelope for the engine discovery tool."""

    engines: list[dict[str, Any]]
    count: int
    query_id: str


class InstanceInfoResult(TypedDict):
    """Compact summary of the SearXNG instance configuration."""

    version: str | None
    instance_name: str | None
    default_language: str | None
    safe_search: int | None
    category_count: int
    engine_count: int
    query_id: str


class HealthResult(TypedDict):
    """Envelope for the health check."""

    status: str
    status_code: int | None
    query_id: str


def _as_list(value: Any) -> list[Any]:
    return list(value) if isinstance(value, list) else []


def search_result(
    payload: dict[str, Any],
    *,
    query: str,
    page: int,
    max_results: int,
    query_id: str,
) -> SearchResult:
    """Trim results to the configured cap and normalize the response shape."""
    rows = _as_list(payload.get("results"))
    items = [row for row in rows if isinstance(row, dict)]
    items = items[:max_results]

    answers = [row for row in _as_list(payload.get("answers")) if isinstance(row, dict)]
    infoboxes = [row for row in _as_list(payload.get("infoboxes")) if isinstance(row, dict)]
    suggestions = [row for row in _as_list(payload.get("suggestions")) if isinstance(row, str)]
    corrections = [row for row in _as_list(payload.get("corrections")) if isinstance(row, str)]
    unresponsive = [
        [str(item) for item in row]
        for row in _as_list(payload.get("unresponsive_engines"))
        if isinstance(row, list)
    ]

    total = payload.get("number_of_results")
    if not isinstance(total, int) or isinstance(total, bool):
        total = 0

    return {
        "query": query,
        "page": page,
        "results": items,
        "answers": answers,
        "infoboxes": infoboxes,
        "suggestions": suggestions,
        "corrections": corrections,
        "unresponsive_engines": unresponsive,
        "number_of_results": total,
        "returned_count": len(items),
        "query_id": query_id,
    }


__all__ = [
    "AutocompleteResult",
    "CategoriesResult",
    "EnginesResult",
    "HealthResult",
    "InstanceInfoResult",
    "SearchResult",
    "search_result",
]
