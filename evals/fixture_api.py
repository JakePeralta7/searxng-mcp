"""A tiny deterministic search backend for the SearXNG evaluation instance.

SearXNG is configured with a custom ``json_engine`` that points at this
service. The MCP server still talks to a real SearXNG instance; only the
upstream result set is fixed, so evaluation answers stay stable.

Run directly:

    python evals/fixture_api.py
"""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

PORT = 9000
CORPUS_PATH = Path(__file__).with_name("corpus.json")
CORPUS: list[dict[str, object]] = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))


def _matches(document: dict[str, object], terms: list[str]) -> bool:
    haystack = " ".join(
        [
            str(document.get("title", "")),
            str(document.get("content", "")),
            str(document.get("url", "")),
            " ".join(str(tag) for tag in document.get("tags", [])),
        ]
    ).lower()
    return all(term in haystack for term in terms)


def _search(query: str) -> list[dict[str, object]]:
    terms = [term for term in query.lower().split() if term]
    documents = [document for document in CORPUS if _matches(document, terms)]
    return [
        {
            "url": document["url"],
            "title": document["title"],
            "content": document["content"],
            "engine": "fixture",
            "category": document.get("category", "general"),
            "tags": document.get("tags", []),
            "publishedDate": document.get("publishedDate"),
            "score": 1.0,
        }
        for document in documents
    ]


class Handler(BaseHTTPRequestHandler):
    """Serve /search and /healthz."""

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        parsed = urlparse(self.path)
        if parsed.path == "/healthz":
            self._send_text(200, "OK")
            return
        if parsed.path == "/search":
            query = parse_qs(parsed.query).get("q", [""])[0]
            results = _search(query)
            body = {
                "query": query,
                "number_of_results": len(results),
                "results": results,
                "answers": [],
                "infoboxes": [],
                "suggestions": [],
                "corrections": [],
                "unresponsive_engines": [],
            }
            self._send_json(200, body)
            return
        self._send_json(404, {"error": "not found"})

    def _send_json(self, status: int, payload: dict[str, object]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_text(self, status: int, text: str) -> None:
        body = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        print(f"fixture-api: {format % args}", file=sys.stderr)


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"fixture-api listening on port {PORT}", file=sys.stderr)
    server.serve_forever()


if __name__ == "__main__":
    main()
