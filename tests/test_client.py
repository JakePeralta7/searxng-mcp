"""HTTP seam: client construction, request routing and response handling."""

from __future__ import annotations

import httpx
import pytest
import respx

import searxng_mcp.server as server
from searxng_mcp import runtime
from searxng_mcp.client import (
    clamp_max_results,
    get_json,
    get_object,
    request,
    validate_page,
)
from searxng_mcp.runtime import SearxngMcpError
from tests.fakes import make_settings


class TestCreateClient:
    def test_tls_insecure_is_forwarded_to_the_transport(self, monkeypatch):
        transport_calls: dict[str, object] = {}
        client_calls: dict[str, object] = {}

        def fake_transport(*, verify=True, limits=None):
            transport_calls["verify"] = verify
            return object()

        class FakeClient:
            def __init__(self, **kwargs):
                client_calls.update(kwargs)

        monkeypatch.setattr(server, "create_transport", fake_transport)
        monkeypatch.setattr(server, "Client", FakeClient)

        server.create_client(make_settings(tls_insecure=True, api_token="secret-token"))

        assert transport_calls["verify"] is False
        assert client_calls["verify"] is False
        assert client_calls["base_url"] == "https://searxng.invalid"
        assert client_calls["follow_redirects"] is True
        headers = client_calls["headers"]
        assert headers["Authorization"] == "Bearer secret-token"
        assert headers["Accept"] == "application/json"

    def test_secure_default_and_no_auth_header(self, monkeypatch):
        transport_calls: dict[str, object] = {}
        client_calls: dict[str, object] = {}

        def fake_transport(*, verify=True, limits=None):
            transport_calls["verify"] = verify
            return object()

        class FakeClient:
            def __init__(self, **kwargs):
                client_calls.update(kwargs)

        monkeypatch.setattr(server, "create_transport", fake_transport)
        monkeypatch.setattr(server, "Client", FakeClient)

        server.create_client(make_settings())

        assert transport_calls["verify"] is True
        assert "Authorization" not in client_calls["headers"]


class TestRequest:
    @respx.mock
    def test_request_joins_a_subpath_base_url(self):
        route = respx.get("https://search.example/searxng/search").respond(json={})
        client = httpx.Client(base_url="https://search.example/searxng")
        request(client, "GET", "search")
        assert route.called
        assert route.calls[0].request.url.path == "/searxng/search"

    @respx.mock
    def test_request_forwards_params(self):
        route = respx.get("https://search.example/search").respond(json={})
        client = httpx.Client(base_url="https://search.example")
        request(client, "GET", "/search", params={"q": "rust", "format": "json"})
        assert dict(route.calls[0].request.url.params) == {"q": "rust", "format": "json"}

    @respx.mock
    def test_request_raises_on_non_2xx(self):
        respx.get("https://search.example/search").respond(status_code=404, text="Not Found")
        client = httpx.Client(base_url="https://search.example")
        with pytest.raises(httpx.HTTPStatusError):
            request(client, "GET", "/search")


class TestJson:
    @respx.mock
    def test_get_json_returns_the_object(self):
        respx.get("https://search.example/config").respond(json={"version": "1.0"})
        client = httpx.Client(base_url="https://search.example")
        assert get_json(client, "/config") == {"version": "1.0"}

    @respx.mock
    def test_non_json_body_is_bad_response(self):
        respx.get("https://search.example/search").respond(
            status_code=200,
            text="<html>login</html>",
            headers={"content-type": "text/html"},
        )
        client = httpx.Client(base_url="https://search.example")
        with pytest.raises(SearxngMcpError) as caught:
            get_json(client, "/search")
        assert caught.value.code == "BAD_RESPONSE"
        assert "search.formats" in str(caught.value)

    @respx.mock
    def test_get_object_rejects_an_array(self):
        respx.get("https://search.example/config").respond(json=[])
        client = httpx.Client(base_url="https://search.example")
        with pytest.raises(SearxngMcpError) as caught:
            get_object(client, "/config")
        assert caught.value.code == "BAD_RESPONSE"


class TestValidation:
    def test_page_valid(self):
        assert validate_page(1) == 1
        assert validate_page(100) == 100

    @pytest.mark.parametrize("value", [0, -1, 101])
    def test_page_out_of_range(self, value):
        with pytest.raises(ValueError, match="page:"):
            validate_page(value)

    def test_page_rejects_bool(self):
        with pytest.raises(ValueError, match="page:"):
            validate_page(True)

    def test_max_results_is_clamped_to_the_cap(self):
        runtime.set_max_results(20)
        assert clamp_max_results(None) == 20
        assert clamp_max_results(5) == 5
        assert clamp_max_results(500) == 20

    @pytest.mark.parametrize("value", [0, -1])
    def test_max_results_must_be_positive(self, value):
        with pytest.raises(ValueError, match="max_results:"):
            clamp_max_results(value)
