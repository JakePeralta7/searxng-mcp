"""Discovery helper behaviour: categories, engines, info and health."""

from __future__ import annotations

import httpx
import respx

from searxng_mcp.helpers.discovery import (
    do_health,
    do_instance_info,
    do_list_categories,
    do_list_engines,
)
from tests.fakes import FakeClient, make_response

CONFIG = {
    "version": "2026.1",
    "instance_name": "searxng-mcp eval",
    "default_language": "en",
    "safe_search": 1,
    "categories": ["images", "general", "news"],
    "engines": [
        {
            "name": "google",
            "categories": ["general"],
            "enabled": True,
            "shortcut": "go",
            "paging": True,
            "safe_search": True,
            "time_range_support": True,
        },
        {
            "name": "fixture",
            "categories": ["general"],
            "enabled": True,
            "shortcut": "fx",
            "paging": False,
            "safe_search": False,
            "time_range_support": False,
        },
        {
            "name": "disabled",
            "categories": ["news"],
            "enabled": False,
            "shortcut": "dis",
            "paging": False,
        },
    ],
}


class TestListCategories:
    def test_reads_config_and_sorts(self):
        client = FakeClient([make_response(CONFIG)])
        result = do_list_categories(client)

        assert client.calls[0].path == "/config"
        assert result["categories"] == ["general", "images", "news"]
        assert result["count"] == 3
        assert result["query_id"]

    def test_falls_back_to_engine_categories(self):
        client = FakeClient([make_response({"engines": CONFIG["engines"]})])
        result = do_list_categories(client)

        assert result["categories"] == ["general", "news"]


class TestListEngines:
    def test_defaults_to_enabled_engines_sorted_by_name(self):
        client = FakeClient([make_response(CONFIG)])
        result = do_list_engines(client)

        assert [engine["name"] for engine in result["engines"]] == ["fixture", "google"]
        assert result["count"] == 2
        fixture = result["engines"][0]
        assert fixture["categories"] == ["general"]
        assert fixture["shortcut"] == "fx"
        assert fixture["paging"] is False
        assert fixture["time_range_support"] is False

    def test_filters_by_category(self):
        client = FakeClient([make_response(CONFIG)])
        result = do_list_engines(client, category="news")

        assert result["engines"] == []

    def test_can_include_disabled_engines(self):
        client = FakeClient([make_response(CONFIG)])
        result = do_list_engines(client, category="news", enabled_only=False)

        assert [engine["name"] for engine in result["engines"]] == ["disabled"]

    def test_accepts_a_mapping_of_engines(self):
        config = {
            "engines": {
                "google": {
                    "categories": ["general"],
                    "enabled": True,
                    "shortcut": "go",
                }
            }
        }
        client = FakeClient([make_response(config)])
        result = do_list_engines(client)

        assert result["engines"][0]["name"] == "google"
        assert result["engines"][0]["shortcut"] == "go"


class TestInstanceInfo:
    def test_compact_summary(self):
        client = FakeClient([make_response(CONFIG)])
        result = do_instance_info(client)

        assert result["version"] == "2026.1"
        assert result["instance_name"] == "searxng-mcp eval"
        assert result["default_language"] == "en"
        assert result["safe_search"] == 1
        assert result["category_count"] == 3
        assert result["engine_count"] == 3
        assert result["query_id"]


class TestHealth:
    def test_ok(self):
        client = FakeClient([make_response(text="OK")])
        result = do_health(client)

        assert client.calls[0].path == "/healthz"
        assert result == {
            "status": "ok",
            "status_code": 200,
            "query_id": result["query_id"],
        }
        assert result["query_id"]

    def test_degraded_on_server_error(self):
        client = FakeClient([make_response(text="down", status=503)])
        result = do_health(client)

        assert result["status"] == "degraded"
        assert result["status_code"] == 503

    @respx.mock
    def test_down_when_transport_fails(self):
        respx.get("https://search.example/healthz").mock(
            side_effect=httpx.ConnectError("connection refused")
        )
        client = httpx.Client(base_url="https://search.example")

        result = do_health(client)

        assert result["status"] == "down"
        assert result["status_code"] is None
