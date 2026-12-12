"""Shared runtime state for searxng-mcp.

This module is the leaf dependency for tool helpers: it owns the single MCP
server instance, the injected HTTP client, the per-call correlation ID, the
tool annotations, the result cap, and error mapping. Keeping it separate from
``server.py`` avoids the import cycle between the entrypoint and the helper
modules.
"""

from __future__ import annotations

import inspect
import logging
import re
import uuid
from collections.abc import Callable
from contextvars import ContextVar
from functools import wraps
from typing import Any

import httpx
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from searxng_mcp._version import __version__

_NAME = "searxng-mcp"
DEFAULT_MAX_RESULTS = 20

logger = logging.getLogger(__name__)

mcp = MCPServer(
    _NAME,
    title="SearXNG",
    description=(
        "SearXNG meta-search over MCP: web, image, news and video results, "
        "autocomplete, and instance/engine discovery."
    ),
    instructions=(
        "SearXNG MCP. Use search to query the instance; use list_categories and "
        "list_engines to discover category and engine names before filtering. "
        "SearXNG aggregates third-party engines: cite result URLs and check "
        "unresponsive_engines when results look incomplete. page is forwarded to "
        "SearXNG; results are capped client-side by max_results."
    ),
    version=__version__,
)

READ_ONLY = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=True,
)

correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)

# Set in ``server.main`` from settings; helpers read them through the getters.
MAX_RESULTS = DEFAULT_MAX_RESULTS
DEFAULT_LANGUAGE: str | None = None
DEFAULT_SAFESEARCH: int | None = None

_client: httpx.Client | None = None

_STATUS_CODES = {
    400: "INVALID_INPUT",
    401: "AUTH_FAILED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    422: "INVALID_INPUT",
    429: "RATE_LIMITED",
}

_SENSITIVE_KEY = re.compile(
    r"(?:^|_)(token|secret|password|passwd|pwd|credential|authorization|api_key|"
    r"query|q)(?:$|_)",
    re.IGNORECASE,
)
_SENSITIVE_VALUE = re.compile(
    r"(?i)\b(password|passwd|pwd|token|secret|credential|api_key|access_token|q|query|"
    r"search_term|term)\s*[:=]\s*([^\s,;&]+)"
)
_QUERY_PARAM = re.compile(r"(?i)([?&](?:q|query)=)([^&#\s]+)")
_JSON_QUERY = re.compile(r"""(?i)(["'](?:q|query)["']\s*:\s*)(["'])(.*?)\2""")
_URL_USERINFO = re.compile(r"(?i)\b([a-z][a-z0-9+.-]*://[^/\s:@]+):([^@\s/]+)@")
_BEARER = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")
_QUOTED = re.compile(r"'([^'\\]|\\.)*'|\"([^\"\\]|\\.)*\"")
_QUOTED_SECRET = re.compile(r"(?i)(token|secret|password|passwd|pwd|credential|api_key|bearer)")


def _redact_quoted(match: re.Match[str]) -> str:
    """Redact secret-looking or long literals but keep short identifiers."""
    token = match.group(0)
    inner = token[1:-1]
    if _QUOTED_SECRET.search(inner) or len(inner) > 64:
        return "[REDACTED]"
    return token


class SearxngMcpError(ToolError):
    """An anticipated tool failure with a machine-readable code."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


def set_client(client: httpx.Client | None) -> None:
    """Inject the HTTP client. Production wiring does this in ``main()``."""
    global _client
    _client = client


def get_client() -> httpx.Client:
    """Return the injected client, failing closed if none was wired."""
    if _client is None:
        raise SearxngMcpError("CONFIG_ERROR", "SearXNG client is not configured")
    return _client


def set_max_results(value: int) -> None:
    """Set the hard cap on results returned by a search tool."""
    global MAX_RESULTS
    MAX_RESULTS = value


def get_max_results() -> int:
    """Return the configured result cap."""
    return MAX_RESULTS


def set_default_language(value: str | None) -> None:
    """Set the language used when a search call omits one."""
    global DEFAULT_LANGUAGE
    DEFAULT_LANGUAGE = value


def get_default_language() -> str | None:
    """Return the configured default search language."""
    return DEFAULT_LANGUAGE


def set_default_safesearch(value: int | None) -> None:
    """Set the safe-search level used when a search call omits one."""
    global DEFAULT_SAFESEARCH
    DEFAULT_SAFESEARCH = value


def get_default_safesearch() -> int | None:
    """Return the configured default safe-search level."""
    return DEFAULT_SAFESEARCH


def new_correlation_id() -> str:
    """Generate a short ID used in logs and result envelopes."""
    return uuid.uuid4().hex[:12]


def get_correlation_id() -> str | None:
    """Return the correlation ID for the current tool call, if any."""
    return correlation_id.get()


def current_query_id() -> str:
    """Return the current correlation ID for result envelopes."""
    return get_correlation_id() or ""


class _CorrelationFilter(logging.Filter):
    """Give records from third-party libraries a correlation ID."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "correlation_id"):
            record.correlation_id = get_correlation_id() or "init"
        return True


def _safe_args(
    fn: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]
) -> dict[str, Any]:
    """Build a log-safe argument summary; queries and secrets are hidden."""
    try:
        bound: dict[Any, Any] = inspect.signature(fn).bind_partial(*args, **kwargs).arguments
    except TypeError:
        bound = dict(enumerate(args)) | kwargs

    safe: dict[str, Any] = {}
    for key, value in bound.items():
        if key == "client":
            continue
        if _SENSITIVE_KEY.search(str(key)):
            safe[str(key)] = "[REDACTED]"
        else:
            safe[str(key)] = str(value)[:200]
    return safe


def safe_message(exc: BaseException) -> str:
    """Redact credentials, search queries and long literals from a message."""
    text = str(exc).strip() or exc.__class__.__name__
    text = _URL_USERINFO.sub(r"\1:[REDACTED]@", text)
    text = _BEARER.sub("Bearer [REDACTED]", text)
    text = _QUERY_PARAM.sub(r"\1[REDACTED]", text)
    text = _JSON_QUERY.sub(r"\1\2[REDACTED]\2", text)
    text = _SENSITIVE_VALUE.sub(r"\1=[REDACTED]", text)
    text = _QUOTED.sub(_redact_quoted, text)
    return text[:300]


def _http_detail(exc: httpx.HTTPStatusError) -> str:
    """Read a JSON ``error``/``message`` field, falling back to the body text."""
    try:
        payload = exc.response.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict):
        message = payload.get("message") or payload.get("error")
        if message:
            return safe_message(RuntimeError(str(message)))
    text = exc.response.text.strip()
    return safe_message(RuntimeError(text)) if text else exc.__class__.__name__


_JSON_DISABLED_HINTS = ("format", "disabled", "not allowed", "not enabled")


def _is_json_disabled(exc: httpx.HTTPStatusError) -> bool:
    """Detect SearXNG's 403 response when the JSON format is not enabled.

    Requires both a ``json`` mention and a format/permission hint so a generic
    WAF or login page that merely contains the word "json" is not mistaken for
    a disabled API.
    """
    if exc.response.status_code != 403:
        return False
    text = exc.response.text.lower()
    return "json" in text and any(hint in text for hint in _JSON_DISABLED_HINTS)


def searxng_errors(fn: Callable[..., Any]) -> Callable[..., Any]:
    """Map helper failures to ``ToolError`` so the model sees a useful message."""

    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        cid = new_correlation_id()
        token = correlation_id.set(cid)
        safe_args = _safe_args(fn, args, kwargs)
        logger.debug(
            "tool_call_start tool=%s args=%s",
            fn.__name__,
            safe_args,
            extra={"correlation_id": cid, "tool": fn.__name__, "safe_args": safe_args},
        )
        try:
            result = fn(*args, **kwargs)
        except SearxngMcpError, ToolError:
            logger.error(
                "tool_call_error tool=%s",
                fn.__name__,
                extra={"correlation_id": cid, "tool": fn.__name__},
            )
            raise
        except httpx.HTTPStatusError as exc:
            message = _http_detail(exc)
            status = exc.response.status_code
            if _is_json_disabled(exc):
                code = "JSON_DISABLED"
                message = (
                    "the SearXNG JSON API is disabled; add 'json' to search.formats "
                    f"in settings.yml and restart SearXNG ({message})"
                )
            elif status >= 500:
                code = "UPSTREAM_ERROR"
            else:
                code = _STATUS_CODES.get(status, "HTTP_ERROR")
            detail = f"HTTP {status}: {message}"
            logger.error(
                "tool_call_error tool=%s error=%s",
                fn.__name__,
                detail,
                extra={"correlation_id": cid, "tool": fn.__name__, "error": detail},
            )
            raise SearxngMcpError(code, detail) from exc
        except (httpx.TransportError, httpx.HTTPError, OSError) as exc:
            message = safe_message(exc)
            logger.error(
                "tool_call_error tool=%s error=%s",
                fn.__name__,
                message,
                extra={"correlation_id": cid, "tool": fn.__name__, "error": message},
            )
            raise SearxngMcpError("UPSTREAM_ERROR", message) from exc
        except ValueError as exc:
            message = safe_message(exc)
            logger.error(
                "tool_call_error tool=%s error=%s",
                fn.__name__,
                message,
                extra={"correlation_id": cid, "tool": fn.__name__, "error": message},
            )
            raise SearxngMcpError("INVALID_INPUT", message) from exc
        except Exception as exc:  # unexpected bug: keep details server-side only
            message = safe_message(exc)
            logger.exception(
                "tool_call_crash tool=%s",
                fn.__name__,
                extra={"correlation_id": cid, "tool": fn.__name__},
            )
            raise SearxngMcpError("INTERNAL_ERROR", f"{exc.__class__.__name__}: {message}") from exc
        else:
            logger.debug(
                "tool_call_end tool=%s",
                fn.__name__,
                extra={"correlation_id": cid, "tool": fn.__name__, "success": True},
            )
            return result
        finally:
            correlation_id.reset(token)

    return wrapper


__all__ = [
    "DEFAULT_MAX_RESULTS",
    "MAX_RESULTS",
    "READ_ONLY",
    "SearxngMcpError",
    "_CorrelationFilter",
    "current_query_id",
    "get_client",
    "get_correlation_id",
    "get_default_language",
    "get_default_safesearch",
    "get_max_results",
    "logger",
    "mcp",
    "new_correlation_id",
    "safe_message",
    "searxng_errors",
    "set_client",
    "set_default_language",
    "set_default_safesearch",
    "set_max_results",
]
