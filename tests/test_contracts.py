"""Structural contracts: registry, docs, annotations, env and boundaries."""

from __future__ import annotations

import asyncio
import re
from pathlib import Path

from searxng_mcp import helpers, runtime, server

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "searxng_mcp"
README = (ROOT / "README.md").read_text(encoding="utf-8", errors="replace")
ENV_EXAMPLE = (ROOT / ".env.example").read_text(encoding="utf-8")

EXPECTED_TOOLS = {
    "autocomplete",
    "get_instance_info",
    "health",
    "list_categories",
    "list_engines",
    "search",
}

OUTPUT_SCHEMAS = {
    "search": {
        "query",
        "page",
        "results",
        "answers",
        "infoboxes",
        "suggestions",
        "corrections",
        "unresponsive_engines",
        "number_of_results",
        "returned_count",
        "query_id",
    },
    "autocomplete": {"query", "suggestions", "query_id"},
    "list_categories": {"categories", "count", "query_id"},
    "list_engines": {"engines", "count", "query_id"},
    "get_instance_info": {
        "version",
        "instance_name",
        "default_language",
        "safe_search",
        "category_count",
        "engine_count",
        "query_id",
    },
    "health": {"status", "status_code", "query_id"},
}

_ENV_LITERAL = re.compile(r"SEARXNG_[A-Z0-9_]+")
_ENV_READ = re.compile(
    r"""(?:os\.environ|env)(?:\[\s*["']([A-Za-z_][A-Za-z0-9_]*)["']|\.get\(\s*["']([A-Za-z_][A-Za-z0-9_]*)["'])"""
)


def _tools() -> list[object]:
    return asyncio.run(runtime.mcp.list_tools())


def _has_description(schema: dict) -> bool:
    if schema.get("description"):
        return True
    return any(branch.get("description") for branch in schema.get("anyOf", []))


def test_registered_tool_names_match_the_plan() -> None:
    names = {tool.name for tool in _tools()}
    assert names == EXPECTED_TOOLS


def test_importing_helpers_registers_every_tool() -> None:
    assert helpers.discovery is not None
    assert helpers.search is not None
    assert {tool.name for tool in _tools()} == EXPECTED_TOOLS


def test_readme_documents_every_tool() -> None:
    documented = set(re.findall(r"^\|\s+`([a-z0-9_]+)\(", README, re.MULTILINE))
    assert documented == EXPECTED_TOOLS


def test_all_tools_are_read_only() -> None:
    for tool in _tools():
        annotations = tool.annotations
        assert annotations is not None, tool.name
        assert annotations.read_only_hint is True, tool.name
        assert annotations.destructive_hint is False, tool.name
        assert annotations.idempotent_hint is True, tool.name
        assert annotations.open_world_hint is True, tool.name


def test_no_tool_is_a_write_tool() -> None:
    for tool in _tools():
        assert not tool.name.startswith(("create_", "update_", "delete_", "merge_", "fork_"))
        assert not tool.name.startswith(("add_", "remove_", "replace_", "dispatch_"))


def test_no_confirm_or_kwargs_parameters() -> None:
    for tool in _tools():
        properties = (tool.input_schema or {}).get("properties", {})
        assert "confirm" not in properties, tool.name
        assert "kwargs" not in properties, tool.name


def test_tool_descriptions_are_one_line() -> None:
    for tool in _tools():
        assert tool.description, tool.name
        assert "\n" not in tool.description, tool.name


def test_key_parameters_have_descriptions() -> None:
    described = {
        "query",
        "categories",
        "engines",
        "language",
        "page",
        "time_range",
        "safesearch",
        "max_results",
        "category",
        "enabled_only",
    }
    for tool in _tools():
        for name, schema in (tool.input_schema or {}).get("properties", {}).items():
            if name in described:
                assert _has_description(schema), f"{tool.name}.{name}"


def test_output_schemas_match_the_result_types() -> None:
    tools = {tool.name: tool for tool in _tools()}
    for name, expected in OUTPUT_SCHEMAS.items():
        assert tools[name].output_schema is not None, name
        assert set(tools[name].output_schema["properties"]) == expected, name


def test_search_input_schema_contains_every_filter() -> None:
    tool = next(tool for tool in _tools() if tool.name == "search")
    properties = set((tool.input_schema or {}).get("properties", {}))
    assert properties == {
        "query",
        "categories",
        "engines",
        "language",
        "page",
        "time_range",
        "safesearch",
        "max_results",
    }


def test_package_advertises_type_information() -> None:
    assert (SRC / "py.typed").is_file()


def test_server_metadata_is_exposed() -> None:
    assert runtime.mcp.name == "searxng-mcp"
    assert runtime.mcp.title == "SearXNG"
    assert runtime.mcp.description
    assert runtime.mcp.instructions
    assert runtime.mcp.version


def test_only_client_and_runtime_import_httpx() -> None:
    importers = {
        path.name for path in SRC.rglob("*.py") if "httpx" in path.read_text(encoding="utf-8")
    }
    assert importers == {"client.py", "runtime.py"}, importers


def test_helpers_do_not_read_the_environment() -> None:
    for path in (SRC / "helpers").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "os.environ" not in text, path.name
        assert "SEARXNG_" not in text, path.name


def test_env_contract() -> None:
    documented = set(re.findall(r"^([A-Z][A-Z0-9_]*)=", ENV_EXAMPLE, re.MULTILINE))
    used: set[str] = set()
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        used.update(_ENV_LITERAL.findall(text))
        for match in _ENV_READ.finditer(text):
            key = match.group(1) or match.group(2)
            if key and key.startswith("SEARXNG_"):
                used.add(key)
    assert used <= documented, f"undocumented env vars: {sorted(used - documented)}"


def test_boot_check_with_env_example() -> None:
    env = dict(re.findall(r"^([A-Z][A-Z0-9_]*)=(.*)$", ENV_EXAMPLE, re.MULTILINE))
    settings = server.load_settings(env)
    assert settings.url == "http://localhost:8088"
    assert settings.timeout == 30.0
    assert settings.tls_insecure is False
    assert settings.max_results == 20
    assert settings.user_agent.startswith("searxng-mcp/")


def test_no_module_reads_the_environment_outside_server() -> None:
    """Only server.py may call os.environ directly."""
    offenders = []
    for path in SRC.rglob("*.py"):
        if path.name == "server.py":
            continue
        if "os.environ" in path.read_text(encoding="utf-8"):
            offenders.append(path.name)
    assert offenders == []
