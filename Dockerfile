# syntax=docker/dockerfile:1

FROM python:3.14-slim AS builder
WORKDIR /app

# Install build dependencies for packages with native extensions.
RUN apt-get update && apt-get install -y --no-install-recommends build-essential && rm -rf /var/lib/apt/lists/*

# Install uv (pinned by SHA256 for reproducibility).
COPY --from=ghcr.io/astral-sh/uv@sha256:df4cae8f3a96d175e2e5f992e597550000edbe78fdc2594d5cd8de1a217f504c /uv /uvx /bin/

# Dependencies layer (cached independently of app source).
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv export --frozen --no-dev --no-emit-project -o requirements.txt && \
    uv pip install --target=/install -r requirements.txt

# App layer.
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install --no-deps --target=/install .


FROM python:3.14-slim
LABEL org.opencontainers.image.title="searxng-mcp" \
      org.opencontainers.image.description="MCP server (stdio) for the SearXNG search API." \
      org.opencontainers.image.licenses="MIT"
RUN groupadd --system app && useradd --system --gid app --home-dir /nonexistent app
COPY --from=builder /install/ /opt/deps/
ENV PYTHONPATH=/opt/deps
RUN python -c "import searxng_mcp.server"
ENV PYTHONUNBUFFERED=1
USER app
ENTRYPOINT ["python", "-m", "searxng_mcp"]
