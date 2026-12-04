"""Test doubles for the HTTP seam (no network)."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

import httpx

from searxng_mcp import runtime
from searxng_mcp.server import Settings


@dataclass
class RecordedCall:
    """One call recorded by the fake client."""

    method: str
    path: str
    params: dict[str, Any] | None = None
    json: dict[str, Any] | None = None


def make_response(
    payload: Any = None,
    *,
    status: int = 200,
    headers: dict[str, str] | None = None,
    text: str | None = None,
) -> httpx.Response:
    """Build a real ``httpx.Response`` so status/JSON handling is exercised."""
    request = httpx.Request("GET", "https://searxng.invalid")
    if text is not None:
        return httpx.Response(status, headers=headers, text=text, request=request)
    return httpx.Response(status, headers=headers, json=payload, request=request)


@dataclass
class FakeClient:
    """Implements the ``httpx.Client`` surface used by the helpers."""

    responses: list[httpx.Response] = field(default_factory=list)
    calls: list[RecordedCall] = field(default_factory=list)

    def queue(self, *responses: httpx.Response) -> FakeClient:
        self.responses.extend(responses)
        return self

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> httpx.Response:
        self.calls.append(RecordedCall(method, path, params, json))
        if self.responses:
            return self.responses.pop(0)
        return make_response({})


def make_settings(**overrides: Any) -> Settings:
    """Build Settings with test defaults."""
    values: dict[str, Any] = {
        "url": "https://searxng.invalid",
        "user_agent": "searxng-mcp/test",
        "timeout": 30.0,
        "tls_insecure": False,
        "api_token": "",
        "language": None,
        "safesearch": None,
        "max_results": 20,
    }
    values.update(overrides)
    return Settings(**values)


def call_tool(name: str, arguments: dict[str, Any]) -> Any:
    """Invoke a registered MCP tool synchronously (tests only)."""
    return asyncio.run(runtime.mcp.call_tool(name, arguments))


__all__ = [
    "FakeClient",
    "RecordedCall",
    "call_tool",
    "make_response",
    "make_settings",
]
