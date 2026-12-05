"""Opt-in end-to-end checks against a built container image.

Set ``SEARXNG_IMAGE`` to an image tag and point ``SEARXNG_URL`` at a live
SearXNG instance, then run ``uv run pytest -q -m image_integration``. CI runs
this after the compose fixture is up; locally, Docker Desktop may need
``SEARXNG_IMAGE_NETWORK=bridge`` and
``SEARXNG_URL=http://host.docker.internal:8088`` instead of host networking.
"""

from __future__ import annotations

import asyncio
import os

import pytest
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

pytestmark = [
    pytest.mark.image_integration,
    pytest.mark.skipif(
        not os.environ.get("SEARXNG_IMAGE"),
        reason="set SEARXNG_IMAGE to a built searxng-mcp image",
    ),
]


def _params() -> StdioServerParameters:
    return StdioServerParameters(
        command="docker",
        args=[
            "run",
            "--rm",
            "-i",
            "--network",
            os.environ.get("SEARXNG_IMAGE_NETWORK", "host"),
            "-e",
            f"SEARXNG_URL={os.environ.get('SEARXNG_URL', 'http://localhost:8088')}",
            os.environ["SEARXNG_IMAGE"],
        ],
    )


async def _exercise() -> None:
    async with stdio_client(_params()) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            assert {"search", "health"} <= {tool.name for tool in tools.tools}

            health = await session.call_tool("health", {})
            assert health.is_error is False
            assert health.structured_content is not None
            assert health.structured_content["status"] == "ok"

            result = await session.call_tool(
                "search",
                {"query": "pensieve", "engines": ["fixture"], "max_results": 3},
            )
            assert result.is_error is False
            assert result.structured_content is not None
            assert result.structured_content["returned_count"] >= 1


def test_image_serves_tools_against_a_live_instance() -> None:
    asyncio.run(_exercise())
