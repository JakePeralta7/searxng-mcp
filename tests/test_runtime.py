"""Runtime behaviour: coded errors, redaction, correlation and config checks."""

from __future__ import annotations

import logging
import re
import subprocess
import sys
import textwrap

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from searxng_mcp import runtime
from searxng_mcp.runtime import SearxngMcpError
from tests.fakes import FakeClient, call_tool, make_response


def test_error_carries_code_and_is_a_tool_error() -> None:
    error = SearxngMcpError("NOT_FOUND", "missing")
    assert isinstance(error, ToolError)
    assert error.code == "NOT_FOUND"
    assert error.message == "missing"
    assert str(error) == "NOT_FOUND: missing"


@pytest.mark.parametrize(
    ("response_kwargs", "expected_code", "expected_detail"),
    [
        pytest.param(
            {"payload": {"error": "no such page"}, "status": 404},
            "NOT_FOUND",
            "no such page",
            id="not-found",
        ),
        pytest.param(
            {"payload": {"error": "bad token"}, "status": 401},
            "AUTH_FAILED",
            None,
            id="auth-failed",
        ),
        pytest.param({"text": "slow down", "status": 429}, "RATE_LIMITED", None, id="rate-limited"),
        pytest.param({"text": "boom", "status": 502}, "UPSTREAM_ERROR", None, id="upstream-error"),
    ],
)
def test_http_status_maps_to_a_code(
    response_kwargs: dict, expected_code: str, expected_detail: str | None
) -> None:
    runtime.set_client(FakeClient([make_response(**response_kwargs)]))
    with pytest.raises(ToolError) as caught:
        call_tool("search", {"query": "x"})
    message = str(caught.value)
    assert expected_code in message
    if expected_detail is not None:
        assert expected_detail in message


@pytest.mark.parametrize(
    ("body", "expected_code", "expected_hint"),
    [
        pytest.param(
            "Forbidden: format json is not enabled",
            "JSON_DISABLED",
            "search.formats",
            id="json-disabled",
        ),
        pytest.param("Forbidden", "FORBIDDEN", None, id="plain"),
        pytest.param("blocked by WAF: json body", "FORBIDDEN", None, id="waf-mentions-json"),
    ],
)
def test_403_body_detection(body: str, expected_code: str, expected_hint: str | None) -> None:
    runtime.set_client(FakeClient([make_response(text=body, status=403)]))
    with pytest.raises(ToolError) as caught:
        call_tool("search", {"query": "x"})
    message = str(caught.value)
    assert expected_code in message
    if expected_hint is not None:
        assert expected_hint in message
    else:
        assert "JSON_DISABLED" not in message


def test_value_error_is_wrapped() -> None:
    @runtime.searxng_errors
    def fails() -> None:
        raise ValueError("bad limit")

    with pytest.raises(SearxngMcpError) as caught:
        fails()
    assert caught.value.code == "INVALID_INPUT"
    assert "bad limit" in str(caught.value)


def test_transport_error_is_wrapped() -> None:
    @runtime.searxng_errors
    def fails() -> None:
        raise httpx.ConnectError("connection refused")

    with pytest.raises(SearxngMcpError) as caught:
        fails()
    assert caught.value.code == "UPSTREAM_ERROR"


def test_anticipated_error_is_preserved() -> None:
    sentinel = runtime.SearxngMcpError("JSON_DISABLED", "nope")

    @runtime.searxng_errors
    def fails() -> None:
        raise sentinel

    with pytest.raises(SearxngMcpError) as caught:
        fails()
    assert caught.value is sentinel


def test_correlation_id_is_set_during_call_and_reset_after() -> None:
    @runtime.searxng_errors
    def current() -> str | None:
        return runtime.get_correlation_id()

    cid = current()
    assert cid is not None
    assert len(cid) == 12
    assert runtime.get_correlation_id() is None


def test_sensitive_arguments_are_redacted(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="searxng_mcp.runtime")

    @runtime.searxng_errors
    def tool(query: str, token: str, password: str) -> str:
        return "ok"

    assert tool("private search", "hunter2", "swordfish") == "ok"
    safe_args = next(record.safe_args for record in caplog.records if hasattr(record, "safe_args"))
    assert safe_args["query"] == "[REDACTED]"
    assert safe_args["token"] == "[REDACTED]"
    assert safe_args["password"] == "[REDACTED]"
    assert "private search" not in str(safe_args)


def test_safe_message_redacts_credentials_but_keeps_short_names() -> None:
    text = runtime.safe_message(
        RuntimeError("failed password=hunter2 for 'src/main.py' at https://u:p@host")
    )
    assert "hunter2" not in text
    assert "u:p@" not in text
    assert "'src/main.py'" in text


@pytest.mark.parametrize(
    "message",
    [
        "bad query q=private+term",
        "GET /search?q=private+term&format=json",
        '{"q": "private term"}',
        "query=private",
        "search_term=private",
    ],
)
def test_safe_message_redacts_search_queries(message: str) -> None:
    text = runtime.safe_message(RuntimeError(message))
    assert "private" not in text


def test_logging_renders_correlation_id_and_safe_tool_arguments() -> None:
    code = textwrap.dedent(
        """
        from searxng_mcp import runtime, server

        server._configure_logging("DEBUG")

        @runtime.searxng_errors
        def sample_tool(query: str) -> str:
            return "ok"

        sample_tool("private search")
        """
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert re.search(r"\[[0-9a-f]{12}\]", result.stderr)
    assert "tool_call_start tool=sample_tool" in result.stderr
    assert "[REDACTED]" in result.stderr
    assert "private search" not in result.stderr


def test_correlation_filter_fills_missing_field() -> None:
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "msg", (), None)
    assert runtime._CorrelationFilter().filter(record) is True
    assert record.correlation_id == "init"


def test_get_client_fails_closed() -> None:
    runtime.set_client(None)
    with pytest.raises(SearxngMcpError) as caught:
        runtime.get_client()
    assert caught.value.code == "CONFIG_ERROR"


def test_schema_validation_is_reported_as_a_tool_error() -> None:
    runtime.set_client(FakeClient())
    with pytest.raises(ToolError) as caught:
        call_tool("search", {"query": ""})
    assert "Error executing tool search" in str(caught.value)
