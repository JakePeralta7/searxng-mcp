# AGENTS.md

Guidance for AI agents working on the searxng-mcp codebase. An MCP server
(stdio) for the SearXNG search API: web, image, news and video search,
autocomplete and instance discovery against any SearXNG instance. See
`README.md`; detailed architecture, SearXNG API, error and test conventions,
and the add-a-tool recipe live in `docs/architecture.md`.

## Commands and verification tiers

- Install: `uv sync --group dev` (Python >= 3.14; creates `.venv`). Do this
  before trusting editor "import could not be resolved" diagnostics against
  `.venv`; mypy config is `[tool.mypy]` in `pyproject.toml`.
- `check` (edit loop): `uv run ruff check . && uv run ruff format --check . && uv run mypy src`.
- `check:commit`: the above plus `uv run pytest -q`.
- Narrow loop after changing a tool signature, env var, or module boundary:
  `uv run pytest tests/test_contracts.py -q`.
- Run: `uv run python -m searxng_mcp` with `SEARXNG_URL`. Logs go to stderr;
  stdout is MCP stdio only.
- Build image: `docker build -t searxng-mcp:dev .`.
- Live checks: start `compose.yaml` (SearXNG + deterministic `fixture` engine),
  set `SEARXNG_INTEGRATION=1`, then `uv run pytest -q -m integration`.
- Dev shell is Windows PowerShell; prefer temp `.py` files over inline
  `python -c "..."` to avoid quoting problems.

## Layout and invariants

- `runtime.py` — single `MCPServer`, injected HTTP client, `ContextVar`
  correlation ID, `READ_ONLY`, result cap/defaults, `SearxngMcpError`,
  log-safe helpers, `searxng_errors`. Helpers import runtime; runtime imports
  no helpers (no cycle).
- `server.py` — `load_settings(env)` -> frozen `Settings` -> `create_client` ->
  stderr logging -> stdio `mcp.run`; `api_token` is `field(repr=False)`. Only
  module reading `os.environ`.
- `client.py` — only other module importing `httpx`; owns base URL, JSON
  decoding, page validation, result cap.
- `schema.py` shared `Annotated` aliases; `results.py` `TypedDict`s
  (`outputSchema`); `helpers/` `search.py` + `discovery.py`, registered via
  `helpers/__init__.py`.
- **No write tools.** No write registration path, `confirm` param, or
  destructive annotation. Every tool uses `annotations=runtime.READ_ONLY`
  (`read_only_hint`/`idempotent_hint`/`open_world_hint` true,
  `destructive_hint` false).
- Tool rules: one-line docstrings; param descriptions from `schema.py`; never
  expose `**kwargs`; explicit keyword filter args; return a `TypedDict` from
  `results.py`, never `dict[str, Any]`; no automatic retries.
- Secret/log safety: never log raw search queries; `runtime._safe_args` redacts
  `query`/`q`; add sensitive names to `runtime._SENSITIVE_KEY`; decorator
  redacts credentials. Never read, print, or commit secrets or `.env`; only
  `.env.example` is canonical.

## SearXNG API and error gotchas

- Base URL `{SEARXNG_URL}` (no version prefix; subpath preserved). `/search`
  requires `format=json` (403 -> `JSON_DISABLED`); pagination is `pageno`, not
  `page`; `categories`/`engines` are comma-separated; no `limit` on `/search`,
  so trim client-side to `max_results`/`SEARXNG_MAX_RESULTS`; `/healthz` is
  plain text (`health` probe reports `degraded`/`down`); surface
  `unresponsive_engines`; never add automatic retries. `/autocompleter` and
  `/config` details are in `docs/architecture.md`.
- Decorate every `do_*` helper with `@runtime.searxng_errors`; raise
  `runtime.SearxngMcpError(code, message)` for anticipated failures; never
  raise plain `RuntimeError` from a helper (generic SDK error). Codes are
  listed in `docs/architecture.md` and defined in `runtime.py`.
- `client.get_json` raises `BAD_RESPONSE` for HTML/non-JSON bodies hinting at
  `search.formats`; never let a login page look like an empty result. Full
  decorator/API details live in `docs/architecture.md`.

## Config / env contract

- `.env.example` is canonical. `load_settings(env)` accepts a mapping so tests
  do not monkeypatch `os.environ`.
- Required: `SEARXNG_URL` (absolute http/https, trailing slash stripped,
  subpath preserved).
- Optional: `SEARXNG_API_TOKEN`, `SEARXNG_USER_AGENT`, `SEARXNG_TIMEOUT`,
  `SEARXNG_TLS_INSECURE`, `SEARXNG_LOG_LEVEL`, `SEARXNG_LANGUAGE`,
  `SEARXNG_SAFESEARCH`, `SEARXNG_MAX_RESULTS`.
- `SEARXNG_TLS_INSECURE` must be applied to the transport itself: httpx ignores
  `Client(verify=...)` when a custom transport is supplied.
- Booleans accept `true/false/1/0/yes/no/on/off` (case-insensitive); invalid
  values abort startup. `SEARXNG_MAX_RESULTS` must be 1–100;
  `SEARXNG_SAFESEARCH` must be 0–2 when set. `tests/test_contracts.py` fails on
  an env var missing from `.env.example`.

## Testing and verification rules

- No network calls in unit tests. `tests/fakes.py` (`FakeClient`,
  `make_response`, `make_settings`, `call_tool`); `tests/conftest.py` clears
  the injected client and resets runtime flags after every test. Domain tests
  call `do_*` with a recording client and assert path/params plus shaping.
- `tests/test_contracts.py` checks the tool registry/README table, read-only
  annotations, one-line descriptions, no `kwargs`/`confirm`, output schemas,
  httpx import boundary, helpers not reading env, and `.env.example` coverage.
  `tests/test_runtime.py` covers error codes, JSON-disabled/bad-response
  detection, redaction and correlation IDs.
- Live tests are skipped unless `SEARXNG_INTEGRATION=1`; target the `fixture`
  engine from `compose.yaml` by default, or any instance engine via
  `SEARXNG_TEST_ENGINE`/`SEARXNG_TEST_QUERY`; read-only.
  `tests/test_image_integration.py` is skipped unless `SEARXNG_IMAGE` is set;
  CI runs it after the compose fixture is healthy. Evals: `evals/searxng.xml`
  (answers assume corpus/compose per `evals/README.md`).
- Adding a tool: follow `docs/architecture.md` § Add a new tool; update
  `EXPECTED_TOOLS`, `OUTPUT_SCHEMAS`, and the README tool table; run
  `check:commit`.

## Docs, trust, releasing

- Live sources of truth: `README.md` (config/tools/result envelopes),
  `.env.example`, `pyproject.toml`, `compose.yaml`, `evals/searxng.xml` +
  `evals/README.md`, `AGENTS.md` (commands/layout/conventions/verification),
  `docs/architecture.md` (detailed reference). Code and this file win over
  Live docs; Live docs win over `README.md` prose. Change this file in the same
  commit when conventions change.
- Releasing: bump `version` in `pyproject.toml` and push `main`; tags are not
  used. CI runs lint/typecheck/tests/Docker build/integration; the release
  workflow publishes `ghcr.io/<owner>/<repo>:<version>` + `:latest` (see
  `README.md` § Releasing).
