"""Shared argument schemas for tool registrations.

Keeping descriptions and constraints in one place means the MCP input schema
and the helper signatures cannot drift apart.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

Query = Annotated[
    str,
    Field(
        description="Search query string.",
        min_length=1,
        max_length=2048,
    ),
]

Categories = Annotated[
    list[str] | None,
    Field(
        description=(
            "SearXNG categories such as ['general', 'news'] or ['images']. "
            "Omit for the instance default; use list_categories to discover names."
        ),
    ),
]

Engines = Annotated[
    list[str] | None,
    Field(
        description=(
            "SearXNG engine names such as ['google', 'duckduckgo']. Omit for all "
            "enabled engines in the category; use list_engines to discover names."
        ),
    ),
]

Language = Annotated[
    str | None,
    Field(
        description="Language code such as 'en' or 'en-US'. Omit for the instance default.",
        min_length=2,
        max_length=32,
    ),
]

Page = Annotated[
    int,
    Field(
        description="1-based result page forwarded to SearXNG as pageno.",
        ge=1,
        le=100,
    ),
]

TimeRange = Annotated[
    Literal["day", "week", "month", "year"] | None,
    Field(description="Restrict results to a time range: day, week, month or year."),
]

SafeSearch = Annotated[
    int | None,
    Field(
        description="Safe search: 0 off, 1 moderate, 2 strict. Omit for the instance default.",
        ge=0,
        le=2,
    ),
]

MaxResults = Annotated[
    int | None,
    Field(
        description=(
            "Maximum results to return. Values above SEARXNG_MAX_RESULTS are clamped to that cap."
        ),
        ge=1,
        le=100,
    ),
]

Category = Annotated[
    str | None,
    Field(
        description="Filter engines by category name, for example 'general' or 'news'.",
        min_length=1,
        max_length=64,
    ),
]

EnabledOnly = Annotated[
    bool,
    Field(description="Only include engines enabled on the instance."),
]

__all__ = [
    "Categories",
    "Category",
    "EnabledOnly",
    "Engines",
    "Language",
    "MaxResults",
    "Page",
    "Query",
    "SafeSearch",
    "TimeRange",
]
