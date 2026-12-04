# Evaluations

`searxng.xml` contains ten read-only questions over the deterministic fixture
corpus in `corpus.json`. The MCP server connects to a **separate SearXNG
instance**; that instance is configured with a custom `json_engine` that reads
from `fixture_api.py`. Only the upstream result set is fixed, so answers stay
stable while the MCP server exercises a real SearXNG.

## Start the fixture

```powershell
docker compose up -d --wait
```

This starts:

- `searxng` on <http://localhost:8088> with JSON enabled and the `fixture`
  engine configured in `docker/searxng/settings.yml`.
- `fixture-api` on port 9000 (internal to the compose network), serving the
  corpus from `corpus.json`.

SearXNG blocks plain-HTTP upstream engines by default, so the `fixture` engine
in `docker/searxng/settings.yml` sets `enable_http: true`. That flag is only for
this local, trusted compose fixture; do not use it for public engines.

Check the instance:

```powershell
Invoke-RestMethod "http://localhost:8088/config" | Select-Object version, instance_name
Invoke-RestMethod "http://localhost:8088/search?q=pensieve&format=json&engines=fixture"
```

## Run the server against it

```powershell
$env:SEARXNG_URL = "http://localhost:8088"
uv run python -m searxng_mcp
```

Use the evaluation runner from the MCP builder skill, or answer the questions
manually with `search`, `list_engines`, `list_categories` and
`get_instance_info`. Every answer is stable for the seeded corpus.

Suggested query patterns:

- `search(query="audit logs retained")`
- `search(query="pensieve modes")`
- `search(query="fixture API port")`
- `search(query="service tokens rotated")`
- `search(query="backups run")`
- `search(query="transport")`
- `list_engines(category="general")`
- `get_instance_info()`

## Live read-only checks

The same fixture backs the opt-in integration suite:

```powershell
$env:SEARXNG_INTEGRATION = "1"
$env:SEARXNG_TEST_ENGINE = "fixture"
uv run pytest -q -m integration
docker compose down -v
```
