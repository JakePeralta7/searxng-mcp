"""searxng-mcp entrypoint: settings, wiring, logging and stdio startup.

Configuration comes exclusively from environment variables; a single HTTP
client serves the process. Every tool is read-only, so helpers register as soon
as the package is imported.
"""

from __future__ import annotations

import logging
import math
import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from searxng_mcp import runtime
from searxng_mcp._version import __version__
from searxng_mcp.client import Client, create_transport

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"0", "false", "no", "off"}

_DEFAULT_TIMEOUT = 30.0
_DEFAULT_MAX_RESULTS = runtime.DEFAULT_MAX_RESULTS
_MAX_RESULTS_CEILING = 100
_LOG_LEVELS = {"CRITICAL", "DEBUG", "ERROR", "INFO", "WARNING"}

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Settings:
    """Validated process configuration."""

    url: str
    user_agent: str
    timeout: float
    tls_insecure: bool
    api_token: str = field(default="", repr=False)
    language: str | None = None
    safesearch: int | None = None
    max_results: int = _DEFAULT_MAX_RESULTS
    log_level: str = "INFO"


def env_bool(name: str, env: Mapping[str, str], default: bool) -> bool:
    """Parse a boolean environment variable, failing closed on bad input."""
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise RuntimeError(f"Invalid boolean for {name}: {raw!r} (use true/false/1/0/yes/no/on/off)")


def _env_int(name: str, raw: str, *, minimum: int, maximum: int) -> int:
    try:
        value = int(raw)
    except ValueError:
        raise RuntimeError(f"Invalid {name}: {raw!r}") from None
    if value < minimum or value > maximum:
        raise RuntimeError(f"{name} must be between {minimum} and {maximum}: {value!r}")
    return value


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """Load and validate settings from a mapping (defaults to ``os.environ``)."""
    env = os.environ if env is None else env

    url = env.get("SEARXNG_URL", "").strip()
    if not url:
        raise RuntimeError("SEARXNG_URL is required")
    try:
        parsed = urlsplit(url)
        hostname = parsed.hostname
    except ValueError:
        raise RuntimeError("SEARXNG_URL must be an absolute http(s) URL with a host") from None
    if parsed.scheme.lower() not in {"http", "https"} or not hostname:
        raise RuntimeError("SEARXNG_URL must be an absolute http(s) URL with a host")
    if parsed.username is not None or parsed.password is not None:
        raise RuntimeError("SEARXNG_URL must not contain credentials")
    if parsed.query or parsed.fragment:
        raise RuntimeError("SEARXNG_URL must not contain a query string or fragment")

    timeout_raw = env.get("SEARXNG_TIMEOUT", "").strip()
    try:
        timeout = float(timeout_raw) if timeout_raw else _DEFAULT_TIMEOUT
    except ValueError:
        raise RuntimeError(f"Invalid SEARXNG_TIMEOUT: {timeout_raw!r}") from None
    if not math.isfinite(timeout) or timeout <= 0:
        raise RuntimeError(f"SEARXNG_TIMEOUT must be a finite positive number: {timeout_raw!r}")

    max_results_raw = env.get("SEARXNG_MAX_RESULTS", "").strip()
    max_results = (
        _env_int(
            "SEARXNG_MAX_RESULTS",
            max_results_raw,
            minimum=1,
            maximum=_MAX_RESULTS_CEILING,
        )
        if max_results_raw
        else _DEFAULT_MAX_RESULTS
    )

    safesearch_raw = env.get("SEARXNG_SAFESEARCH", "").strip()
    safesearch = (
        _env_int("SEARXNG_SAFESEARCH", safesearch_raw, minimum=0, maximum=2)
        if safesearch_raw
        else None
    )

    language = env.get("SEARXNG_LANGUAGE", "").strip() or None

    log_level = env.get("SEARXNG_LOG_LEVEL", "").strip().upper() or "INFO"
    if log_level not in _LOG_LEVELS:
        raise RuntimeError(
            f"SEARXNG_LOG_LEVEL must be one of {', '.join(sorted(_LOG_LEVELS))}: {log_level!r}"
        )

    return Settings(
        url=url.rstrip("/"),
        api_token=env.get("SEARXNG_API_TOKEN", "").strip(),
        user_agent=env.get("SEARXNG_USER_AGENT", "").strip() or f"searxng-mcp/{__version__}",
        timeout=timeout,
        tls_insecure=env_bool("SEARXNG_TLS_INSECURE", env, False),
        language=language,
        safesearch=safesearch,
        max_results=max_results,
        log_level=log_level,
    )


def create_client(settings: Settings) -> Client:
    """Build the production HTTP client from validated settings."""
    verify = not settings.tls_insecure
    headers = {
        "User-Agent": settings.user_agent,
        "Accept": "application/json",
    }
    if settings.api_token:
        headers["Authorization"] = f"Bearer {settings.api_token}"
    return Client(
        base_url=settings.url,
        headers=headers,
        timeout=settings.timeout,
        verify=verify,
        transport=create_transport(verify=verify),
        follow_redirects=True,
    )


def _configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stderr)
    handler.addFilter(runtime._CorrelationFilter())
    # ``force`` replaces the handler the MCP SDK installs while importing
    # ``runtime``; without it ``basicConfig`` would be a no-op and the
    # correlation ID format would never reach stderr.
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s [%(correlation_id)s] %(message)s",
        handlers=[handler],
        force=True,
    )


def main() -> None:
    """Wire the client and run the stdio MCP server."""
    settings = load_settings()
    runtime.set_max_results(settings.max_results)
    runtime.set_default_language(settings.language)
    runtime.set_default_safesearch(settings.safesearch)
    _configure_logging(settings.log_level)

    runtime.set_client(create_client(settings))

    logger.info(
        "server_start version=%s instance=%s max_results=%s",
        __version__,
        settings.url,
        settings.max_results,
    )
    runtime.mcp.run(transport="stdio")


# Importing the helper package registers every read tool.
from searxng_mcp import helpers  # noqa: E402,F401

if __name__ == "__main__":
    main()
