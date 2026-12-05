"""Search and autocomplete helper behaviour."""

from __future__ import annotations

from typing import Any

import pytest

from searxng_mcp import runtime
from searxng_mcp.helpers.search import do_autocomplete, do_search
from tests.fakes import FakeClient, make_response


def payload(**overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "query": "rust",
        "results": [{"title": "Rust", "url": "https://example.com/rust"}],
        "answers": [],
        "infoboxes": [],
        "suggestions": [],
        "corrections": [],
        "unresponsive_engines": [],
        "number_of_results": 1,
    }
    data.update(overrides)
    return data


class TestDoSearch:
    def test_forwards_every_filter(self):
        client = FakeClient([make_response(payload())])
        result = do_search(
            client,
            "rust",
            categories=["general", "news"],
            engines=["google", "bing"],
            language="de",
            page=2,
            time_range="week",
            safesearch=2,
            max_results=10,
        )

        assert client.calls[0].path == "/search"
        assert client.calls[0].params == {
            "q": "rust",
            "format": "json",
            "pageno": 2,
            "categories": "general,news",
            "engines": "google,bing",
            "language": "de",
            "time_range": "week",
            "safesearch": 2,
        }
        assert result["query"] == "rust"
        assert result["page"] == 2
        assert result["returned_count"] == 1
        assert result["query_id"]

    def test_omits_unset_filters(self):
        client = FakeClient([make_response(payload())])
        do_search(client, "rust")

        assert client.calls[0].params == {"q": "rust", "format": "json", "pageno": 1}

    def test_applies_runtime_defaults(self):
        runtime.set_default_language("fr")
        runtime.set_default_safesearch(1)
        client = FakeClient([make_response(payload())])
        do_search(client, "rust")

        assert client.calls[0].params["language"] == "fr"
        assert client.calls[0].params["safesearch"] == 1

    def test_tool_language_overrides_runtime_default(self):
        runtime.set_default_language("fr")
        client = FakeClient([make_response(payload())])
        do_search(client, "rust", language="en")

        assert client.calls[0].params["language"] == "en"

    def test_empty_category_and_engine_values_are_dropped(self):
        client = FakeClient([make_response(payload())])
        do_search(client, "rust", categories=["", "  "], engines=[])

        assert "categories" not in client.calls[0].params
        assert "engines" not in client.calls[0].params

    def test_results_are_trimmed_to_the_cap(self):
        runtime.set_max_results(3)
        rows = [{"title": str(index)} for index in range(5)]
        client = FakeClient([make_response(payload(results=rows, number_of_results=5))])

        result = do_search(client, "rust")

        assert result["returned_count"] == 3
        assert [row["title"] for row in result["results"]] == ["0", "1", "2"]
        assert result["number_of_results"] == 5

    def test_explicit_max_results_is_clamped(self):
        runtime.set_max_results(3)
        rows = [{"title": str(index)} for index in range(5)]
        client = FakeClient([make_response(payload(results=rows))])

        result = do_search(client, "rust", max_results=100)

        assert result["returned_count"] == 3

    def test_missing_and_malformed_fields_are_normalized(self):
        client = FakeClient(
            [
                make_response(
                    {
                        "results": [1, "x", {"title": "ok"}],
                        "answers": [1, {"answer": "yes"}],
                        "suggestions": [1, "next"],
                        "corrections": [1, "fixed"],
                        "unresponsive_engines": [1, ["google", "timeout"]],
                        "number_of_results": "many",
                    }
                )
            ]
        )

        result = do_search(client, "rust")

        assert result["results"] == [{"title": "ok"}]
        assert result["answers"] == [{"answer": "yes"}]
        assert result["suggestions"] == ["next"]
        assert result["corrections"] == ["fixed"]
        assert result["unresponsive_engines"] == [["google", "timeout"]]
        assert result["number_of_results"] == 0

    @pytest.mark.parametrize("page", [0, 101])
    def test_invalid_page_raises(self, page):
        client = FakeClient([make_response(payload())])
        with pytest.raises(runtime.SearxngMcpError) as caught:
            do_search(client, "rust", page=page)
        assert caught.value.code == "INVALID_INPUT"


class TestDoAutocomplete:
    def test_accepts_a_json_array(self):
        client = FakeClient([make_response(["rust", "rustlang"])])
        result = do_autocomplete(client, "ru")

        assert result["suggestions"] == ["rust", "rustlang"]
        assert client.calls[0].path == "/autocompleter"
        assert client.calls[0].params == {"q": "ru"}

    def test_accepts_a_suggestions_object(self):
        client = FakeClient([make_response({"suggestions": ["rust", 1]})])
        result = do_autocomplete(client, "ru")

        assert result["suggestions"] == ["rust"]

    def test_unexpected_shape_is_bad_response(self):
        client = FakeClient([make_response("nope")])
        with pytest.raises(runtime.SearxngMcpError) as caught:
            do_autocomplete(client, "ru")

        assert caught.value.code == "BAD_RESPONSE"

    def test_object_without_suggestions_is_bad_response(self):
        client = FakeClient([make_response({"error": "proxy failure"})])
        with pytest.raises(runtime.SearxngMcpError) as caught:
            do_autocomplete(client, "ru")

        assert caught.value.code == "BAD_RESPONSE"

    def test_non_list_suggestions_is_bad_response(self):
        client = FakeClient([make_response({"suggestions": "rust"})])
        with pytest.raises(runtime.SearxngMcpError) as caught:
            do_autocomplete(client, "ru")

        assert caught.value.code == "BAD_RESPONSE"
