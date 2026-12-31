"""Endpoint discovery: paste the site link OR the direct MCP endpoint."""
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from mcp_score.client import (  # noqa: E402
    MCPClientError, candidate_endpoints, extract_hints, fetch_server_info,
    hints_from_json, is_endpoint_like)

INIT = {"jsonrpc": "2.0", "id": 1, "result": {
    "protocolVersion": "2025-03-26",
    "capabilities": {"tools": {}},
    "serverInfo": {"name": "mock-mcp", "version": "1.0.0"},
    "instructions": "Mock server for discovery tests, long enough to pass."}}
TOOLS = {"jsonrpc": "2.0", "id": 2, "result": {"tools": [{
    "name": "get_time", "description": "Get the current time in a timezone.",
    "inputSchema": {"type": "object", "properties": {
        "tz": {"type": "string", "description": "IANA timezone name"}},
        "required": ["tz"]},
    "annotations": {"readOnlyHint": True}}]}}


def make_server(routes):
    """routes: {(method, path): (status, content_type, body)}; records hits."""
    hits = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _reply(self, method):
            hits.append((method, self.path))
            status, ctype, body = routes.get(
                (method, self.path), (404, "text/plain", "not found"))
            if callable(body):
                body = body(self)
            data = body.encode() if isinstance(body, str) else body
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._reply("GET")

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            payload = json.loads(self.rfile.read(length) or b"{}")
            method = payload.get("method", "")
            if method == "notifications/initialized":
                self.send_response(202)
                self.send_header("Content-Length", "0")
                self.end_headers()
                hits.append(("POST", self.path))
                return
            key = ("POST", self.path)
            if key in routes and routes[key][0] == 200 and routes[key][1] == "application/json":
                body = INIT if method == "initialize" else TOOLS
                hits.append(key)
                data = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            self._reply("POST")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}", hits


LANDING = ("<!doctype html><html><head><title>Mock</title></head>"
           "<body><h1>Mock MCP</h1><p>Connect your agent.</p></body></html>")


class DiscoveryTests(unittest.TestCase):
    def run_server(self, routes):
        server, base, hits = make_server(routes)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return base, hits

    def test_landing_page_discovers_mcp(self):
        base, hits = self.run_server({
            ("GET", "/"): (200, "text/html", LANDING),
            ("POST", "/"): (200, "text/html", LANDING),
            ("POST", "/mcp"): (200, "application/json", "{}"),
        })
        progress = []
        info = fetch_server_info(url=base + "/", timeout=5,
                                 on_discovery=progress.append)
        self.assertEqual(info.server_name, "mock-mcp")
        self.assertEqual(info.endpoint_url, base + "/mcp")
        self.assertEqual(info.tried_endpoints, [base + "/", base + "/mcp"])
        self.assertTrue(any("Searching" in m for m in progress))
        self.assertTrue(any("Found it" in m for m in progress))

    def test_direct_endpoint_unchanged(self):
        base, hits = self.run_server({
            ("POST", "/mcp"): (200, "application/json", "{}"),
        })
        info = fetch_server_info(url=base + "/mcp", timeout=5)
        self.assertEqual(info.endpoint_url, base + "/mcp")
        self.assertEqual(info.tried_endpoints, [base + "/mcp"])
        self.assertFalse(any(m == "GET" for m, _ in hits))

    def test_well_known_json_hint(self):
        base, _ = self.run_server({
            ("GET", "/"): (200, "text/html", LANDING),
            ("POST", "/"): (200, "text/html", LANDING),
            ("GET", "/.well-known/mcp.json"): (
                200, "application/json",
                json.dumps({"servers": [{"url": "/gateway/mcp-endpoint",
                                         "transport": "streamable-http"}]})),
            ("POST", "/gateway/mcp-endpoint"): (200, "application/json", "{}"),
        })
        info = fetch_server_info(url=base + "/", timeout=5)
        self.assertEqual(info.endpoint_url, base + "/gateway/mcp-endpoint")

    def test_html_hint(self):
        page = LANDING.replace("Connect your agent.",
                               "Endpoint: <code>/custom/mcp</code>")
        base, _ = self.run_server({
            ("GET", "/docs"): (200, "text/html", page),
            ("POST", "/docs"): (200, "text/html", page),
            ("POST", "/custom/mcp"): (200, "application/json", "{}"),
        })
        info = fetch_server_info(url=base + "/docs", timeout=5)
        self.assertEqual(info.endpoint_url, base + "/custom/mcp")

    def test_total_failure_lists_tried(self):
        base, _ = self.run_server({
            ("GET", "/"): (200, "text/html", LANDING),
            ("POST", "/"): (200, "text/html", LANDING),
        })
        with self.assertRaises(MCPClientError) as ctx:
            fetch_server_info(url=base + "/", timeout=5)
        msg = str(ctx.exception)
        self.assertIn("could not find an MCP endpoint", msg)
        self.assertIn("doesn't seem to have an MCP server", msg)
        self.assertIn(base + "/mcp", msg)
        self.assertIn("site link or the direct MCP endpoint", msg)

    def test_direct_auth_stops_discovery(self):
        base, hits = self.run_server({
            ("POST", "/mcp"): (401, "application/json", "{}"),
        })
        with self.assertRaises(MCPClientError) as ctx:
            fetch_server_info(url=base + "/mcp", timeout=5)
        self.assertIn("401", str(ctx.exception))
        self.assertEqual(hits, [("POST", "/mcp")])

    def test_candidates_same_origin_and_stripping(self):
        cands = candidate_endpoints(
            "https://example.com/docs/guide",
            hints=["https://evil.example/mcp", "/hinted/mcp"])
        self.assertNotIn("https://evil.example/mcp", cands)
        self.assertEqual(cands[0], "https://example.com/hinted/mcp")
        self.assertIn("https://example.com/docs/mcp", cands)
        self.assertIn("https://example.com/mcp", cands)
        self.assertIn("https://example.com/.well-known/mcp", cands)
        self.assertEqual(len(cands), len(set(cands)))

    def test_hint_extraction(self):
        hints = extract_hints(
            '<meta name="mcp" content="https://x.example/mcp">'
            "<code>/api/mcp</code> see https://github.com/a/b/mcp",
            "https://x.example/")
        self.assertIn("https://x.example/mcp", hints)
        self.assertIn("https://x.example/api/mcp", hints)
        self.assertFalse(any("github" in h for h in hints))
        self.assertEqual(
            hints_from_json('{"mcp": {"url": "/mcp"}}', "https://x.example/"),
            ["https://x.example/mcp"])
        self.assertTrue(is_endpoint_like("https://x.example/mcp"))
        self.assertFalse(is_endpoint_like("https://x.example/"))


if __name__ == "__main__":
    unittest.main()
