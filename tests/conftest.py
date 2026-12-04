"""Shared fixtures: every test starts and ends with a clean runtime."""

from __future__ import annotations

import pytest

from searxng_mcp import runtime


@pytest.fixture(autouse=True)
def reset_runtime():
    """Clear the injected client and restore default runtime flags."""
    runtime.set_client(None)
    runtime.set_max_results(runtime.DEFAULT_MAX_RESULTS)
    runtime.set_default_language(None)
    runtime.set_default_safesearch(None)
    yield
    runtime.set_client(None)
    runtime.set_max_results(runtime.DEFAULT_MAX_RESULTS)
    runtime.set_default_language(None)
    runtime.set_default_safesearch(None)
