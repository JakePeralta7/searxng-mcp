"""Search and autocomplete tools."""

from __future__ import annotations

from typing import Any

from searxng_mcp import runtime
from searxng_mcp.client import Client, clamp_max_results, get_json, validate_page
from searxng_mcp.helpers._shared import one
from searxng_mcp.results import AutocompleteResult, SearchResult, search_result
from searxng_mcp.schema import (
    Categories,
    Engines,
    Language,
    MaxResults,
    Page,
    Query,
    SafeSearch,
    TimeRange,
)


def _csv(values: list[str] | None) -> str | None:
    """Join non-empty values for a comma-separated SearXNG parameter."""
    if not values:
        return None
    joined = ",".join(item.strip() for item in values if item and item.strip())
    return joined or None


@runtime.searxng_errors
def do_search(
    client: Client,
    query: str,
    categories: list[str] | None = None,
    engines: list[str] | None = None,
    language: str | None = None,
    page: int = 1,
    time_range: str | None = None,
    safesearch: int | None = None,
    max_results: int | None = None,
) -> SearchResult:
    """Search SearXNG and return a trimmed, normalized envelope."""
    params: dict[str, Any] = {
        "q": query,
        "format": "json",
        "pageno": validate_page(page),
    }

    category_csv = _csv(categories)
    if category_csv:
        params["categories"] = category_csv
    engine_csv = _csv(engines)
    if engine_csv:
        params["engines"] = engine_csv

    resolved_language = language or runtime.get_default_language()
    if resolved_language:
        params["language"] = resolved_language
    if time_range:
        params["time_range"] = time_range

    resolved_safesearch = safesearch if safesearch is not None else runtime.get_default_safesearch()
    if resolved_safesearch is not None:
        params["safesearch"] = resolved_safesearch

    limit = clamp_max_results(max_results)
    payload = one(client, "/search", params=params)
    return search_result(
        payload,
        query=query,
        page=page,
        max_results=limit,
        query_id=runtime.current_query_id() or runtime.new_correlation_id(),
    )


@runtime.searxng_errors
def do_autocomplete(client: Client, query: str) -> AutocompleteResult:
    """Fetch autocomplete suggestions for a partial query."""
    payload = get_json(client, "/autocompleter", params={"q": query})
    raw: Any
    if isinstance(payload, list):
        raw = payload
    elif isinstance(payload, dict) and ("suggestions" in payload or "data" in payload):
        raw = payload.get("suggestions", payload.get("data"))
    else:
        raise runtime.SearxngMcpError(
            "BAD_RESPONSE",
            "SearXNG returned an unexpected autocomplete response: expected a JSON "
            "array or an object with suggestions/data",
        )
    if not isinstance(raw, list):
        raise runtime.SearxngMcpError(
            "BAD_RESPONSE",
            "SearXNG returned an unexpected autocomplete response: suggestions is not a list",
        )
    suggestions = [item for item in raw if isinstance(item, str)]
    return {
        "query": query,
        "suggestions": suggestions,
        "query_id": runtime.current_query_id() or runtime.new_correlation_id(),
    }


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def search(
    query: Query,
    categories: Categories = None,
    engines: Engines = None,
    language: Language = None,
    page: Page = 1,
    time_range: TimeRange = None,
    safesearch: SafeSearch = None,
    max_results: MaxResults = None,
) -> SearchResult:
    """Search the SearXNG instance across web, image, news or video results."""
    return do_search(
        runtime.get_client(),
        query,
        categories,
        engines,
        language,
        page,
        time_range,
        safesearch,
        max_results,
    )


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def autocomplete(query: Query) -> AutocompleteResult:
    """Get autocomplete suggestions for a partial search query."""
    return do_autocomplete(runtime.get_client(), query)


__all__ = ["autocomplete", "do_autocomplete", "do_search", "search"]
