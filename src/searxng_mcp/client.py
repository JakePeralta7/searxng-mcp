"""The only place searxng-mcp talks HTTP.

Provides a small wrapper around an ``httpx.Client`` so domain helpers never
touch httpx directly. All paths are joined onto the configured SearXNG base
URL, which may include a subpath.
"""

from __future__ import annotations

from typing import Any

import httpx

from searxng_mcp import runtime

_DEFAULT_LIMITS = httpx.Limits(
    max_connections=20,
    max_keepalive_connections=5,
    keepalive_expiry=30.0,
)

# Public alias so helpers never import httpx directly (contract-enforced).
Client = httpx.Client


def create_transport(
    *, verify: bool = True, limits: httpx.Limits | None = None
) -> httpx.BaseTransport:
    """Create an HTTP transport with pooling and the requested TLS policy.

    The transport must carry ``verify`` itself: ``httpx.Client`` ignores its own
    ``verify`` argument whenever a custom transport is supplied.
    """
    return httpx.HTTPTransport(verify=verify, limits=limits or _DEFAULT_LIMITS)


def _url(path: str) -> str:
    return path if path.startswith("/") else f"/{path}"


def request(
    client: httpx.Client,
    method: str,
    path: str,
    *,
    params: dict[str, Any] | None = None,
) -> httpx.Response:
    """Send a request against SearXNG and raise on non-2xx.

    ``path`` is relative to the instance base URL (leading slash optional).
    Non-2xx responses raise :class:`httpx.HTTPStatusError`, which the
    ``@runtime.searxng_errors`` decorator converts into a coded ToolError.
    """
    resp = client.request(method, _url(path), params=params)
    resp.raise_for_status()
    return resp


def probe(client: httpx.Client, path: str) -> int | None:
    """Return a response's status code without raising.

    Used by ``health`` so a 5xx or an unreachable instance can be reported as
    ``degraded``/``down`` instead of becoming a tool error. Transport failures
    return ``None``.
    """
    try:
        return client.request("GET", _url(path)).status_code
    except httpx.HTTPError:
        return None


def get_json(
    client: httpx.Client,
    path: str,
    *,
    params: dict[str, Any] | None = None,
) -> Any:
    """GET a JSON document, mapping an HTML/non-JSON body to a clear error."""
    resp = request(client, "GET", path, params=params)
    try:
        return resp.json()
    except ValueError as exc:
        raise runtime.SearxngMcpError(
            "BAD_RESPONSE",
            "SearXNG returned a non-JSON response; check SEARXNG_URL and that "
            "search.formats includes json",
        ) from exc


def get_object(
    client: httpx.Client,
    path: str,
    *,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """GET a JSON object."""
    payload = get_json(client, path, params=params)
    if not isinstance(payload, dict):
        raise runtime.SearxngMcpError(
            "BAD_RESPONSE",
            f"SearXNG returned an unexpected response for {path}: expected a JSON object",
        )
    return payload


def validate_page(page: int, *, maximum: int = 100) -> int:
    """Validate the 1-based page number forwarded as SearXNG ``pageno``."""
    if not isinstance(page, int) or isinstance(page, bool) or page < 1:
        raise ValueError(f"page: must be >= 1 (got {page!r})")
    if page > maximum:
        raise ValueError(f"page: must be <= {maximum} (got {page!r})")
    return page


def clamp_max_results(max_results: int | None) -> int:
    """Resolve a caller limit against the configured hard cap."""
    cap = runtime.get_max_results()
    if max_results is None:
        return cap
    if not isinstance(max_results, int) or isinstance(max_results, bool) or max_results < 1:
        raise ValueError(f"max_results: must be >= 1 (got {max_results!r})")
    return min(max_results, cap)


__all__ = [
    "Client",
    "clamp_max_results",
    "create_transport",
    "get_json",
    "get_object",
    "probe",
    "request",
    "validate_page",
]
