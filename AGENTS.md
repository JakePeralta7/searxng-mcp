# AGENTS.md

Guidance for AI agents working on the searxng-mcp codebase.

## Purpose

An MCP server (stdio) for the SearXNG search API: web, image, news and video search, autocomplete and instance discovery against any SearXNG instance. See `README.md`.

## Commands and verification tiers

- Install: `uv sync --group dev` (Python >= 3.14; creates `.venv`).
- `check` (edit loop): `uv run ruff check . && uv run ruff format --check . && uv run mypy src`.
- `check:commit`: the above plus `uv run pytest -q`.
- Narrow loop: `uv run pytest tests/test_contracts.py -q` after changing a tool
  signature, env var, or module boundary.
- Run: `uv run python -m searxng_mcp` with `SEARXNG_URL`. Logs go to stderr;
  stdout is MCP stdio only.
- Build image: `docker build -t searxng-mcp:dev .`.
- Live checks: start `compose.yaml` (SearXNG + deterministic `fixture` engine),
  set `SEARXNG_INTEGRATION=1`, then `uv run pytest -q -m integration`.
- Mypy config lives in `pyproject.toml` (`[tool.mypy]`); install deps
  (`uv sync --group dev`) before trusting editor "import could not be
  resolved" diagnostics against `.venv`.
- The dev shell is Windows PowerShell; prefer temp `.py` files over inline
  `python -c "..."` to avoid quoting problems.

## Layout / architecture

- `src/searxng_mcp/runtime.py` — the single `MCPServer`, the injected HTTP
  client, the `ContextVar` correlation ID, the `READ_ONLY` annotation, the
  result cap and default language/safe-search, `SearxngMcpError`, the log-safe
  argument/error helpers, and the `searxng_errors` decorator. Helpers import
  this module; it imports no helpers, so there is no cycle.
- `src/searxng_mcp/server.py` — `load_settings(env)` → frozen `Settings` →
  `create_client` → stderr logging → `mcp.run(transport="stdio")`.
  `api_token` is `field(repr=False)`.
- `src/searxng_mcp/client.py` — the ONLY module that imports `httpx` (plus
  `runtime` for exception types). It owns the base URL, JSON decoding, page
  validation and the result cap.
- `src/searxng_mcp/schema.py` — shared `Annotated` argument aliases (`Query`,
  `Categories`, `Engines`, `Page`, `TimeRange`, `SafeSearch`, `MaxResults`,
  ...) so descriptions and constraints live in one place.
- `src/searxng_mcp/results.py` — `SearchResult`, `AutocompleteResult`,
  `CategoriesResult`, `EnginesResult`, `InstanceInfoResult`, `HealthResult`
  TypedDicts. Returning these gives the SDK a real `outputSchema`.
- `src/searxng_mcp/helpers/` — `search.py` (search/autocomplete),
  `discovery.py` (categories/engines/config/health).
- There are **no write tools**. `helpers/__init__.py` imports the domain modules,
  which registers every tool at import time. Do not add a write registration
  path, `confirm` parameter, or destructive annotation.

## SearXNG API conventions

- Base URL is `{SEARXNG_URL}` with no API version prefix; it may include a
  subpath such as `https://host/searxng`.
- `GET /search` must include `format=json`. Without JSON enabled server-side,
  SearXNG returns 403 and the server maps it to `JSON_DISABLED`.
- Search pagination is `pageno`, not `page`; `categories` and `engines` are
  comma-separated query params.
- SearXNG does not expose `limit` on `/search`; the server trims results
  client-side to `max_results` and `SEARXNG_MAX_RESULTS`.
- `GET /autocompleter?q=...` returns a JSON array of suggestions.
- `GET /config` is the source for categories, engines, version and defaults.
  `engines` may be a list or a mapping; `_engine_rows` normalizes both.
- `GET /healthz` returns plain text, not JSON. The `health` tool uses
  `client.probe` so 5xx responses report `degraded` and transport failures
  report `down` instead of raising a tool error.
- `unresponsive_engines` in a search response means one or more upstream
  engines failed; surface it rather than treating the response as an error.
- Never add automatic retries: SearXNG instances are often shared and
  rate-limited.

## Tool conventions

- Every tool has `annotations=runtime.READ_ONLY` (`read_only_hint=true`,
  `destructive_hint=false`, `idempotent_hint=true`, `open_world_hint=true`).
- Tool docstrings are one line; parameter descriptions come from `schema.py`.
- Never expose `**kwargs` (the SDK renders it as one unusable string parameter).
- Free-form filters use explicit keyword arguments.
- Never log raw search queries. `runtime._safe_args` redacts `query`/`q` by
  parameter name; add sensitive names to `runtime._SENSITIVE_KEY` if you
  introduce one.
- Return a TypedDict from `results.py` so the SDK publishes an `outputSchema`.

## Error handling

- Decorate every `do_*` helper with `@runtime.searxng_errors` so failures become
  coded `ToolError`s.
- Raise `runtime.SearxngMcpError(code, message)` for anticipated failures.
  Codes: `INVALID_INPUT`, `AUTH_FAILED`, `FORBIDDEN`, `JSON_DISABLED`,
  `NOT_FOUND`, `RATE_LIMITED`, `UPSTREAM_ERROR`, `BAD_RESPONSE`, `HTTP_ERROR`,
  `CONFIG_ERROR`, `INTERNAL_ERROR`.
- The decorator sets and resets the correlation ID, logs safe arguments, maps
  HTTP status codes, detects the JSON-disabled 403, and redacts credentials
  from messages.
- `client.get_json` raises `BAD_RESPONSE` for HTML/non-JSON bodies with a hint
  about `search.formats`; do not let a login page look like an empty result.
- A plain `RuntimeError` reaches the model as a generic "Error executing tool
  <name>", so never raise one from a helper.

## Config / env conventions

- `.env.example` is the canonical list. `load_settings(env)` accepts a mapping
  so tests do not monkeypatch `os.environ`.
- Required: `SEARXNG_URL` (absolute http/https, trailing slash stripped,
  subpath preserved).
- Optional: `SEARXNG_API_TOKEN`, `SEARXNG_USER_AGENT`, `SEARXNG_TIMEOUT`,
  `SEARXNG_TLS_INSECURE`, `SEARXNG_LOG_LEVEL`, `SEARXNG_LANGUAGE`,
  `SEARXNG_SAFESEARCH`, `SEARXNG_MAX_RESULTS`.
- `SEARXNG_TLS_INSECURE` must be applied to the transport itself: httpx ignores
  `Client(verify=...)` when a custom transport is supplied.
- Booleans accept `true/false/1/0/yes/no/on/off` (case-insensitive); invalid
  values abort startup. `SEARXNG_MAX_RESULTS` must be 1–100; `SEARXNG_SAFESEARCH`
  must be 0–2 when set. `tests/test_contracts.py` fails on an env var missing
  from `.env.example`.

## Testing rules

- No network calls in unit tests. `tests/fakes.py` provides `FakeClient`,
  `make_response`, `make_settings` and `call_tool`; `tests/conftest.py` clears
  the injected client and resets runtime flags after every test.
- Domain tests call `do_*` helpers directly with a recording client and assert
  request path/params plus result shaping.
- `tests/test_contracts.py` introspects `runtime.mcp.list_tools()` and asserts
  the registry matches `EXPECTED_TOOLS` and the README table, every tool is
  read-only, descriptions are one line, no tool exposes `kwargs` or `confirm`,
  output schemas match the TypedDicts, only `client.py`/`runtime.py` import
  httpx, helpers do not read the environment, and `.env.example` covers every
  env var.
- `tests/test_runtime.py` covers error codes, JSON-disabled detection,
  bad-response detection, redaction and correlation IDs.
- Live checks live in `tests/test_integration.py` and are skipped unless
  `SEARXNG_INTEGRATION=1`. They target the deterministic `fixture` engine from
  `compose.yaml` by default, or any instance engine via `SEARXNG_TEST_ENGINE`
  and `SEARXNG_TEST_QUERY`; they are read-only by design.
- `tests/test_image_integration.py` drives a built image over MCP stdio and is
  skipped unless `SEARXNG_IMAGE` is set. CI runs it after the compose fixture is
  healthy; it is the end-to-end check for the published container, not just the
  source tree.
- The evaluation set is `evals/searxng.xml`; its answers assume the corpus and
  compose instance described in `evals/README.md`.

## Add a new tool (recipe)

1. Add a `do_<tool>(client: Client, ...)` helper in the right domain module; use
   `client.get_object` (or `client.get_json` for non-object payloads) for JSON.
2. Validate identifiers through the `schema.py` aliases, page bounds through
   `client.validate_page`, and result counts through
   `client.clamp_max_results`.
3. Add a thin synchronous `@runtime.mcp.tool(annotations=runtime.READ_ONLY)`
   wrapper with a one-line docstring.
4. Return a TypedDict from `results.py`; do not return `dict[str, Any]`.
5. Add a helper test and update `tests/test_contracts.py`'s `EXPECTED_TOOLS`,
   `OUTPUT_SCHEMAS` and the README tool table.
6. Run `uv run pytest tests/test_contracts.py -q`, then `check:commit`.

## Docs index

| Doc | Trust | Consult when |
| --- | --- | --- |
| `README.md` | Live | Configuring the server, tool list, result envelopes |
| `.env.example` | Live | Adding or renaming an environment variable |
| `pyproject.toml` | Live | Dependencies, scripts, Python version |
| `compose.yaml` | Live | Running the deterministic SearXNG fixture |
| `evals/searxng.xml` | Live | Evaluation questions and stable answers |
| `AGENTS.md` | Live | Commands, layout, conventions, verification tiers |

Code and this instruction file win over Live docs; Live docs win over
`README.md` prose where they disagree. If you change a convention, change this
file in the same commit.

## Releasing

Every push to `main` runs lint, typecheck, tests, docker build and integration
in the CI workflow. The release workflow triggers only after CI succeeds, builds
the image once, smoke-tests it, then publishes `ghcr.io/<owner>/<repo>:<version>`
and `:latest`, where `<version>` is read from `pyproject.toml`. Releasing = bump
`version` in `pyproject.toml` and push to main. Git tags are not used for
releases.
