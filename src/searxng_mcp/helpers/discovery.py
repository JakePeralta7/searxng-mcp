"""Instance discovery tools: categories, engines, config summary and health."""

from __future__ import annotations

from typing import Any

from searxng_mcp import runtime
from searxng_mcp.client import Client, probe
from searxng_mcp.helpers._shared import one
from searxng_mcp.results import (
    CategoriesResult,
    EnginesResult,
    HealthResult,
    InstanceInfoResult,
)
from searxng_mcp.schema import Category, EnabledOnly


def _engine_rows(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize the ``engines`` field, which may be a list or a mapping."""
    raw = config.get("engines")
    if isinstance(raw, dict):
        rows: list[dict[str, Any]] = []
        for name, value in raw.items():
            if isinstance(value, dict):
                row = dict(value)
                row.setdefault("name", name)
            else:
                row = {"name": name}
            rows.append(row)
        return rows
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict)]
    return []


def _categories_of(engine: dict[str, Any]) -> list[str]:
    raw = engine.get("categories")
    if isinstance(raw, list):
        return [str(item) for item in raw if item]
    if isinstance(raw, str):
        return [item.strip() for item in raw.split(",") if item.strip()]
    return []


def _engine_summary(engine: dict[str, Any]) -> dict[str, Any]:
    name = engine.get("name")
    shortcut = engine.get("shortcut")
    return {
        "name": str(name) if name is not None else "",
        "categories": _categories_of(engine),
        "enabled": bool(engine.get("enabled", True)),
        "shortcut": str(shortcut) if shortcut is not None else None,
        "paging": bool(engine.get("paging", False)),
        "safe_search": bool(engine.get("safe_search", engine.get("safesearch", False))),
        "time_range_support": bool(engine.get("time_range_support", False)),
    }


def _category_names(config: dict[str, Any], engines: list[dict[str, Any]]) -> list[str]:
    """Read categories from config, falling back to categories used by engines."""
    raw = config.get("categories")
    names: list[str] = []
    if isinstance(raw, dict):
        names = [str(key) for key in raw]
    elif isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                name = item.get("name")
                if name:
                    names.append(str(name))
            elif isinstance(item, str):
                names.append(item)
    if not names:
        names = [category for engine in engines for category in _categories_of(engine)]
    return sorted(dict.fromkeys(name for name in names if name))


def _as_int(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


@runtime.searxng_errors
def do_list_categories(client: Client) -> CategoriesResult:
    """Return the categories exposed by the instance."""
    config = one(client, "/config")
    categories = _category_names(config, _engine_rows(config))
    return {
        "categories": categories,
        "count": len(categories),
        "query_id": runtime.current_query_id() or runtime.new_correlation_id(),
    }


@runtime.searxng_errors
def do_list_engines(
    client: Client,
    category: str | None = None,
    enabled_only: bool = True,
) -> EnginesResult:
    """Return engine summaries, optionally filtered by category and enabled state."""
    config = one(client, "/config")
    engines = [_engine_summary(row) for row in _engine_rows(config)]
    if category:
        engines = [engine for engine in engines if category in engine["categories"]]
    if enabled_only:
        engines = [engine for engine in engines if engine["enabled"]]
    engines.sort(key=lambda engine: engine["name"])
    return {
        "engines": engines,
        "count": len(engines),
        "query_id": runtime.current_query_id() or runtime.new_correlation_id(),
    }


@runtime.searxng_errors
def do_instance_info(client: Client) -> InstanceInfoResult:
    """Return a compact summary of the instance configuration."""
    config = one(client, "/config")
    engines = _engine_rows(config)
    categories = _category_names(config, engines)

    version = config.get("version")
    instance_name = config.get("instance_name")
    default_language = config.get("default_language") or config.get("default_locale") or None

    return {
        "version": str(version) if version is not None else None,
        "instance_name": str(instance_name) if instance_name is not None else None,
        "default_language": str(default_language) if default_language else None,
        "safe_search": _as_int(config.get("safe_search")),
        "category_count": len(categories),
        "engine_count": len(engines),
        "query_id": runtime.current_query_id() or runtime.new_correlation_id(),
    }


@runtime.searxng_errors
def do_health(client: Client) -> HealthResult:
    """Check the instance health endpoint."""
    status_code = probe(client, "/healthz")
    if status_code is None:
        status = "down"
    elif status_code == 200:
        status = "ok"
    else:
        status = "degraded"
    return {
        "status": status,
        "status_code": status_code,
        "query_id": runtime.current_query_id() or runtime.new_correlation_id(),
    }


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def list_categories() -> CategoriesResult:
    """List the search categories exposed by the SearXNG instance."""
    return do_list_categories(runtime.get_client())


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def list_engines(category: Category = None, enabled_only: EnabledOnly = True) -> EnginesResult:
    """List engines, optionally filtered by category, with their capabilities."""
    return do_list_engines(runtime.get_client(), category, enabled_only)


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def get_instance_info() -> InstanceInfoResult:
    """Get the instance version, name, defaults and engine/category counts."""
    return do_instance_info(runtime.get_client())


@runtime.mcp.tool(annotations=runtime.READ_ONLY)
def health() -> HealthResult:
    """Check that the SearXNG instance is reachable and healthy."""
    return do_health(runtime.get_client())


__all__ = [
    "do_health",
    "do_instance_info",
    "do_list_categories",
    "do_list_engines",
    "get_instance_info",
    "health",
    "list_categories",
    "list_engines",
]
