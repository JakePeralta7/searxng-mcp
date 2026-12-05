"""Opt-in checks against a live SearXNG instance.

Set ``SEARXNG_INTEGRATION=1`` and ``SEARXNG_URL`` before running:

    uv run pytest -q -m integration

The default compose fixture exposes an engine named ``fixture`` with a stable
corpus. To test another instance, set ``SEARXNG_TEST_ENGINE`` and
``SEARXNG_TEST_QUERY`` to an engine and query that instance can serve:

    $env:SEARXNG_TEST_ENGINE = "duckduckgo"
    $env:SEARXNG_TEST_QUERY = "openai"

Set ``SEARXNG_TEST_ENGINE`` to an empty string to let SearXNG choose engines.
"""

from __future__ import annotations

import os

import pytest

from searxng_mcp import server
from searxng_mcp.helpers.discovery import (
    do_health,
    do_instance_info,
    do_list_categories,
    do_list_engines,
)
from searxng_mcp.helpers.search import do_autocomplete, do_search
from searxng_mcp.runtime import SearxngMcpError

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.environ.get("SEARXNG_INTEGRATION") != "1",
        reason="set SEARXNG_INTEGRATION=1 to run live SearXNG checks",
    ),
]

ENGINE = os.environ.get("SEARXNG_TEST_ENGINE", "fixture")
QUERY = os.environ.get("SEARXNG_TEST_QUERY", "pensieve")


@pytest.fixture(scope="module")
def client():
    settings = server.load_settings(os.environ)
    c = server.create_client(settings)
    yield c
    c.close()


def test_health(client):
    result = do_health(client)
    assert result["status"] == "ok"
    assert result["status_code"] == 200


def test_categories_include_general(client):
    result = do_list_categories(client)
    assert "general" in result["categories"]
    assert result["count"] >= 1


def test_configured_engine_is_visible(client):
    if not ENGINE:
        pytest.skip("SEARXNG_TEST_ENGINE is empty; engine discovery not asserted")
    result = do_list_engines(client, category="general")
    names = {engine["name"] for engine in result["engines"]}
    assert ENGINE in names


def test_search_returns_results(client):
    result = do_search(
        client,
        QUERY,
        engines=[ENGINE] if ENGINE else None,
        max_results=5,
    )

    assert result["query"] == QUERY
    assert result["returned_count"] >= 1
    assert result["returned_count"] <= 5
    for row in result["results"]:
        assert row.get("title")
        assert row.get("url")
    assert result["query_id"]


def test_autocomplete_returns_a_list(client):
    try:
        result = do_autocomplete(client, "sea")
    except SearxngMcpError as exc:
        if exc.code in {"NOT_FOUND", "FORBIDDEN"}:
            pytest.skip(f"instance does not expose autocomplete: {exc.code}")
        raise
    assert isinstance(result["suggestions"], list)


def test_instance_info_reports_counts(client):
    result = do_instance_info(client)
    assert result["engine_count"] >= 1
    assert result["category_count"] >= 1
