#!/usr/bin/env python3
"""Expose LiteLLM's Exa search endpoint as an MCP tool.

Runs either over stdio (local use) or as a stateless Streamable HTTP server.
The gateway keeps ``EXA_API_KEY`` server-side; this bridge forwards the
caller's existing LiteLLM API key and never stores one itself. Only the Python
standard library is required.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SERVER_NAME = "search"
SERVER_VERSION = "0.1.0"
DEFAULT_SEARCH_URL = "https://ai.esek.se/v1/search/exa-search"
MAX_BODY_BYTES = 1_000_000

TOOL = {
    "name": "web",
    "description": (
        "Search the web with Exa through the E-sektionen LiteLLM gateway. "
        "Returns result titles, URLs, and snippets."
    ),
    "inputSchema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query.",
            },
            "max_results": {
                "type": "integer",
                "minimum": 1,
                "maximum": 20,
                "description": "Number of results to return (default 5).",
            },
        },
        "required": ["query"],
        "additionalProperties": False,
    },
}


class GatewayError(RuntimeError):
    """The LiteLLM gateway rejected or failed the search request."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


def search(arguments: dict, api_key: str) -> str:
    query = arguments.get("query")
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")

    max_results = arguments.get("max_results", 5)
    if isinstance(max_results, bool) or not isinstance(max_results, int):
        raise TypeError("max_results must be an integer")
    if not 1 <= max_results <= 20:
        raise ValueError("max_results must be between 1 and 20")

    search_url = os.environ.get("LITELLM_SEARCH_URL", DEFAULT_SEARCH_URL)
    timeout = float(os.environ.get("LITELLM_SEARCH_TIMEOUT", "30"))
    body = json.dumps({"query": query, "max_results": max_results}).encode("utf-8")
    request = urllib.request.Request(
        search_url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace").strip()
        raise GatewayError(
            f"search gateway returned HTTP {exc.code}: {detail}", exc.code
        ) from exc
    except urllib.error.URLError as exc:
        raise GatewayError(f"could not reach the search gateway: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise GatewayError("search gateway returned invalid JSON") from exc

    results = payload.get("results") or []
    if not results:
        return f"No results for {query!r}."

    lines = []
    for index, result in enumerate(results, 1):
        title = result.get("title") or result.get("url") or "(untitled)"
        lines.append(f"{index}. {title}")
        if result.get("url"):
            lines.append(f"   {result['url']}")
        snippet = (result.get("snippet") or "").strip()
        if snippet:
            lines.append(f"   {snippet}")
    return "\n".join(lines)


def process(request: object, api_key: str) -> dict | None:
    """Handle one JSON-RPC message. Returns None for notifications."""
    if not isinstance(request, dict):
        return {
            "jsonrpc": "2.0",
            "id": None,
            "error": {"code": -32600, "message": "invalid request"},
        }

    method = request.get("method")
    request_id = request.get("id")
    params = request.get("params") or {}

    if method == "initialize":
        # This server only implements tools, so echoing the client's requested
        # revision is enough for the supported subset.
        protocol_version = params.get("protocolVersion") or "2024-11-05"
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersion": protocol_version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": [TOOL]}}
    if method == "tools/call":
        if params.get("name") != TOOL["name"]:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {
                    "code": -32602,
                    "message": f"unknown tool: {params.get('name')}",
                },
            }
        try:
            text = search(params.get("arguments") or {}, api_key)
            is_error = False
        except (ValueError, TypeError, GatewayError) as exc:
            text = str(exc)
            is_error = True
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "content": [{"type": "text", "text": text}],
                "isError": is_error,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": request_id, "result": {}}
    if method in ("notifications/initialized", "notifications/cancelled"):
        return None
    if request_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": {"code": -32601, "message": f"method not found: {method}"},
    }


def request_api_key(headers) -> str:
    authorization = headers.get("Authorization", "")
    if authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    litellm_key = headers.get("x-litellm-api-key", "")
    if litellm_key.lower().startswith("bearer "):
        litellm_key = litellm_key[7:]
    return litellm_key.strip()


class MCPHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = f"litellm-search-mcp/{SERVER_VERSION}"

    def _reply(self, status: int, payload: dict | None = None) -> None:
        body = (
            b""
            if payload is None
            else json.dumps(payload, ensure_ascii=False).encode("utf-8")
        )
        self.send_response(status)
        if payload is not None:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body:
            self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path in ("/health", "/healthz"):
            self._reply(200, {"status": "ok"})
        else:
            self._reply(405, {"error": "method not allowed"})

    def do_POST(self) -> None:
        if self.path not in ("/", "/mcp"):
            self._reply(404, {"error": "not found"})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._reply(400, {"error": "invalid Content-Length"})
            return
        if length > MAX_BODY_BYTES:
            self._reply(413, {"error": "request body too large"})
            return

        api_key = request_api_key(self.headers)
        if not api_key:
            self._reply(401, {"error": "missing LiteLLM API key"})
            return

        raw = self.rfile.read(length)
        try:
            request = json.loads(raw)
        except json.JSONDecodeError:
            self._reply(
                400,
                {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32700, "message": "parse error"},
                },
            )
            return

        if isinstance(request, list):
            responses = [
                item
                for entry in request
                if (item := process(entry, api_key)) is not None
            ]
            if not responses:
                self._reply(202)
            else:
                self._reply(200, responses)
            return

        response = process(request, api_key)
        if response is None:
            self._reply(202)
        else:
            self._reply(200, response)

    def log_message(self, fmt: str, *args) -> None:
        # Never log headers; they carry the caller's API key.
        sys.stderr.write(f"{self.address_string()} {fmt % args}\n")
        sys.stderr.flush()


def run_http(address: str) -> None:
    host, _, port = address.rpartition(":")
    if not host or not port.isdigit():
        raise SystemExit(f"invalid --http address: {address!r} (expected host:port)")
    server = ThreadingHTTPServer((host, int(port)), MCPHandler)
    print(f"litellm_search_mcp: listening on http://{address}", file=sys.stderr)
    server.serve_forever()


def run_stdio() -> None:
    api_key = os.environ.get("LITELLM_API_KEY", "").strip()
    if not api_key:
        print("litellm_search_mcp: LITELLM_API_KEY is not set", file=sys.stderr)

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            response = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "parse error"},
            }
        else:
            response = process(request, api_key)

        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--http",
        metavar="HOST:PORT",
        help="serve Streamable HTTP MCP instead of stdio",
    )
    args = parser.parse_args()

    if args.http:
        run_http(args.http)
    else:
        run_stdio()


if __name__ == "__main__":
    main()
