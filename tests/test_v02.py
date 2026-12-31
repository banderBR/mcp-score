"""Tests for v0.2.0: serve mode, leaderboard, and new checker rules."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import mcp_score  # noqa: E402
from mcp_score.checker import check_server  # noqa: E402
from mcp_score.client import ServerInfo  # noqa: E402
from mcp_score.leaderboard import (  # noqa: E402
    Row, load_entries, render_leaderboard, rows_from_reports, score_entries)
from mcp_score.server import TOOLS, handle_message, serve  # noqa: E402

FAKE = os.path.join(os.path.dirname(__file__), "fake_server.py")
ROOT = os.path.join(os.path.dirname(__file__), "..")


def make_info(tools, **kwargs):
    defaults = dict(
        transport="stdio", server_name="test", server_version="1.0.0",
        protocol_version="2025-03-26", capabilities={"tools": {}},
        instructions="Use the tools carefully and read results before acting on them.",
        tools=tools)
    defaults.update(kwargs)
    return ServerInfo(**defaults)


GOOD_TOOL = {
    "name": "search_documents",
    "description": "Search the document store by keyword. Read-only; returns titles and ids.",
    "inputSchema": {"type": "object",
                    "properties": {"query": {"type": "string", "description": "Keywords",
                                             "maxLength": 200}},
                    "required": ["query"], "additionalProperties": False},
    "annotations": {"readOnlyHint": True},
}


class TestServeMode(unittest.TestCase):
    def test_initialize_and_tools_list(self):
        reply = handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                "params": {"protocolVersion": "2025-03-26"}})
        self.assertEqual(reply["result"]["serverInfo"]["name"], "mcp-score")
        self.assertEqual(reply["result"]["protocolVersion"], "2025-03-26")
        reply = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = [t["name"] for t in reply["result"]["tools"]]
        self.assertEqual(names, ["score_server", "score_tools", "compare_scores",
                                 "compare_servers", "leaderboard_lookup"])

    def test_notification_gets_no_reply(self):
        self.assertIsNone(handle_message(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_unknown_method_and_tool(self):
        reply = handle_message({"jsonrpc": "2.0", "id": 3, "method": "nope"})
        self.assertEqual(reply["error"]["code"], -32601)
        reply = handle_message({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                                "params": {"name": "nope", "arguments": {}}})
        self.assertEqual(reply["error"]["code"], -32602)

    def test_score_tools_call(self):
        reply = handle_message({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                                "params": {"name": "score_tools",
                                           "arguments": {"tools": [GOOD_TOOL]}}})
        result = reply["result"]
        self.assertFalse(result["isError"])
        self.assertGreaterEqual(result["structuredContent"]["score"], 80)

    def test_score_server_requires_exactly_one_target(self):
        reply = handle_message({"jsonrpc": "2.0", "id": 6, "method": "tools/call",
                                "params": {"name": "score_server", "arguments": {}}})
        self.assertTrue(reply["result"]["isError"])

    def test_own_server_scores_well(self):
        info = make_info(TOOLS, server_name="mcp-score",
                         instructions="Audit servers and tool lists; findings are actionable.")
        report = check_server(info)
        self.assertGreaterEqual(report.score, 85, [f.message for f in report.findings])

    def test_serve_stdio_round_trip(self):
        requests = "\n".join(json.dumps(m) for m in [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                        "clientInfo": {"name": "test", "version": "1"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "score_server",
                        "arguments": {"command": f"{sys.executable} {FAKE} good"}}},
        ]) + "\n"
        out = io.StringIO()
        self.assertEqual(serve(io.StringIO(requests), out), 0)
        replies = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(len(replies), 2)
        payload = replies[1]["result"]["structuredContent"]
        self.assertEqual(payload["server"]["name"], "fake-good")
        self.assertGreaterEqual(payload["score"], 85)


class TestLeaderboard(unittest.TestCase):
    def test_render_sorted_with_failures(self):
        rows = [Row(name="beta", score=70, grade="C", tools=3, token_estimate=100,
                    categories={"Documentation": (20, 30)}),
                Row(name="alpha", score=90, grade="A", tools=5, token_estimate=200),
                Row(name="broken", error="timed out")]
        md = render_leaderboard(rows)
        self.assertLess(md.index("alpha"), md.index("beta"))
        self.assertIn("Could not be audited", md)
        self.assertIn("timed out", md)

    def test_load_entries_validation(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump([{"name": "x"}], fh)
            path = fh.name
        with self.assertRaises(ValueError):
            load_entries(path)
        os.unlink(path)

    def test_score_entries_with_fake_and_failure(self):
        entries = [{"name": "fake-good", "command": f"{sys.executable} {FAKE} good"},
                   {"name": "missing", "command": "definitely-not-a-real-command-xyz"}]
        rows = score_entries(entries, timeout=10)
        self.assertGreaterEqual(rows[0].score, 85)
        self.assertIsNone(rows[1].score)
        self.assertTrue(rows[1].error)

    def test_rows_from_example_reports(self):
        rows = rows_from_reports(os.path.join(ROOT, "examples"))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].score, 81)


class TestNewCheckerRules(unittest.TestCase):
    def messages(self, tools):
        return " ".join(f.message for f in check_server(make_info(tools)).findings)

    def test_contradictory_annotations(self):
        tool = dict(GOOD_TOOL, annotations={"readOnlyHint": True, "destructiveHint": True})
        self.assertIn("Contradictory", self.messages([tool]))

    def test_hidden_characters(self):
        tool = dict(GOOD_TOOL, description=GOOD_TOOL["description"] + "\u200bhidden")
        self.assertIn("invisible", self.messages([tool]))

    def test_secret_shaped_default(self):
        tool = json.loads(json.dumps(GOOD_TOOL))
        tool["inputSchema"]["properties"]["query"]["default"] = "sk-ant-" + "a" * 24
        self.assertIn("credential-shaped", self.messages([tool]))

    def test_required_unknown_parameter(self):
        tool = json.loads(json.dumps(GOOD_TOOL))
        tool["inputSchema"]["required"] = ["query", "nope"]
        self.assertIn("unknown parameter", self.messages([tool]))

    def test_confusable_tool_names(self):
        other = dict(GOOD_TOOL, name="search-documents")
        self.assertIn("differ only by case/punctuation",
                      self.messages([GOOD_TOOL, other]))


class TestVersionConsistency(unittest.TestCase):
    def test_version_matches_pyproject(self):
        with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as fh:
            self.assertIn(f'version = "{mcp_score.__version__}"', fh.read())


if __name__ == "__main__":
    unittest.main()
