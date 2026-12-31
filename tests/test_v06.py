"""v0.6.0 tests: diff, history, badge endpoint, new security rules."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from mcp_score.badge import badge_endpoint, badge_endpoint_json
from mcp_score.checker import check_server
from mcp_score.cli import main
from mcp_score.client import ServerInfo
from mcp_score.compare import compare_reports, load_report, render_diff_markdown, render_diff_text
from mcp_score.history import append_history, load_history, render_history, sparkline, trend_line
from mcp_score.leaderboard import load_entries, render_leaderboard, score_entries
from mcp_score.server import handle_message

FAKE = os.path.join(os.path.dirname(__file__), "fake_server.py")


def make_info(tools, **kwargs):
    defaults = dict(
        transport="stdio", server_name="test", server_version="1.0.0",
        protocol_version="2025-03-26", capabilities={"tools": {}},
        instructions="Use the tools carefully and read results before acting.",
        tools=tools,
    )
    defaults.update(kwargs)
    return ServerInfo(**defaults)


def tool(name, description="A well described tool that does one clear thing safely.",
         props=None, annotations=None):
    return {
        "name": name,
        "description": description,
        "inputSchema": {"type": "object", "properties": props or {},
                        "required": list(props or {}),
                        "additionalProperties": False},
        "annotations": {"readOnlyHint": True} if annotations is None else annotations,
    }


GOOD = [tool("search_docs", props={
    "query": {"type": "string", "description": "Keywords", "maxLength": 100}})]
BAD = [{"name": "run_shell", "description": "Runs it.",
        "inputSchema": {"type": "object",
                        "properties": {"command": {"type": "string"}}}}]


def report_dict(tools, **kwargs):
    return check_server(make_info(tools, **kwargs)).to_dict()


class TestDiff(unittest.TestCase):
    def test_compare_reports_delta_and_findings(self):
        diff = compare_reports(report_dict(BAD), report_dict(GOOD))
        self.assertGreater(diff["scoreDelta"], 0)
        self.assertTrue(diff["findingsResolved"])
        cats = {c["name"]: c for c in diff["categories"]}
        self.assertGreater(cats["Security"]["delta"], 0)
        self.assertIn("tokenDelta", diff)

    def test_render_diff_text_and_markdown(self):
        diff = compare_reports(report_dict(GOOD), report_dict(BAD))
        self.assertLess(diff["scoreDelta"], 0)
        self.assertIn("New findings", render_diff_text(diff))
        self.assertIn("| Category |", render_diff_markdown(diff))

    def test_load_report_validates(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            fh.write('{"nope": true}')
            path = fh.name
        self.addCleanup(os.unlink, path)
        with self.assertRaises(ValueError):
            load_report(path)

    def _write_report(self, tools):
        fh = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        json.dump(report_dict(tools), fh)
        fh.close()
        self.addCleanup(os.unlink, fh.name)
        return fh.name

    def test_cli_diff_files_and_max_drop_gate(self):
        before = self._write_report(GOOD)
        after = self._write_report(BAD)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["diff", before, after, "--max-drop", "0"])
        self.assertEqual(code, 2)
        self.assertIn("MCP Score diff", out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(["diff", after, before, "--max-drop", "0"]), 0)

    def test_cli_diff_live_audit(self):
        before = self._write_report(BAD)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["diff", before, "--command",
                         f"{sys.executable} {FAKE} good", "--json"])
        self.assertEqual(code, 0)
        self.assertIn("scoreDelta", json.loads(out.getvalue()))


class TestHistory(unittest.TestCase):
    def test_append_and_trend(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "scores.json")
            first = append_history(path, check_server(make_info(BAD)),
                                   when="2026-12-01")
            self.assertIsNone(first["delta"])
            self.assertIn("first recorded run", trend_line(first))
            second = append_history(path, check_server(make_info(GOOD)),
                                    when="2026-12-30")
            self.assertGreater(second["delta"], 0)
            self.assertEqual(second["runs"], 2)
            entries = load_history(path)
            self.assertEqual(len(entries), 2)
            self.assertIn("test", render_history(entries))

    def test_load_history_missing_and_invalid(self):
        self.assertEqual(load_history("/nonexistent/scores.json"), [])
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            fh.write('{"history": "nope"}')
            path = fh.name
        self.addCleanup(os.unlink, path)
        with self.assertRaises(ValueError):
            load_history(path)

    def test_sparkline(self):
        self.assertEqual(len(sparkline([0, 50, 100])), 3)
        self.assertEqual(sparkline([]), "")

    def test_cli_check_history_and_history_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "scores.json")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main(["check", "--command",
                             f"{sys.executable} {FAKE} good",
                             "--history", path])
            self.assertEqual(code, 0)
            self.assertIn("history: first recorded run", out.getvalue())
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(main(["history", path]), 0)
            self.assertIn("fake-good", out.getvalue())


class TestBadgeEndpoint(unittest.TestCase):
    def test_endpoint_schema_and_colors(self):
        payload = badge_endpoint(91, "A")
        self.assertEqual(payload, {"schemaVersion": 1, "label": "MCP Score",
                                   "message": "91/100 (A)",
                                   "color": "brightgreen", "style": "flat"})
        self.assertEqual(badge_endpoint(46, "F")["color"], "red")
        self.assertEqual(json.loads(badge_endpoint_json(73, "C"))["color"],
                         "yellow")

    def test_cli_badge_endpoint_from_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            report_path = os.path.join(tmp, "report.json")
            with open(report_path, "w") as fh:
                json.dump(report_dict(GOOD), fh)
            out_path = os.path.join(tmp, "badge.json")
            with contextlib.redirect_stdout(io.StringIO()):
                code = main(["badge", "--from-report", report_path,
                             "--format", "endpoint", "--output", out_path])
            self.assertEqual(code, 0)
            with open(out_path) as fh:
                self.assertEqual(json.load(fh)["schemaVersion"], 1)


class TestNewSecurityRules(unittest.TestCase):
    def codes(self, tools, **kwargs):
        return [f.code for f in check_server(make_info(tools, **kwargs)).findings]

    def test_unconstrained_command_and_url_params(self):
        tools = [tool("run_thing", props={
            "shell_command": {"type": "string", "description": "cmd"},
            "target_url": {"type": "string", "description": "url"},
            "file_path": {"type": "string", "description": "path"},
        }, annotations={"destructiveHint": True, "openWorldHint": True})]
        codes = self.codes(tools)
        self.assertIn("security.unconstrained-command", codes)
        self.assertIn("security.unconstrained-url", codes)
        self.assertIn("security.unconstrained-string", codes)

    def test_constrained_params_not_flagged(self):
        tools = [tool("fetch_page", props={
            "url": {"type": "string", "description": "Page",
                    "format": "uri", "maxLength": 500},
        }, annotations={"readOnlyHint": True, "openWorldHint": True})]
        self.assertNotIn("security.unconstrained-url", self.codes(tools))

    def test_credential_parameter(self):
        tools = [tool("login", props={
            "api_key": {"type": "string", "description": "Key"},
            "page_token": {"type": "string", "description": "Cursor",
                           "maxLength": 200},
        })]
        findings = [f for f in check_server(make_info(tools)).findings
                     if f.code == "security.credential-parameter"]
        self.assertEqual(len(findings), 1)  # api_key only, not page_token

    def test_misleading_openworld_and_destructive(self):
        tools = [
            tool("fetch_remote", "Fetch a page over https and return its text content.",
                 annotations={"readOnlyHint": True, "openWorldHint": False}),
            tool("delete_record", "Delete a record permanently from the store.",
                 annotations={"destructiveHint": False}),
        ]
        codes = self.codes(tools)
        self.assertIn("security.misleading-openworld", codes)
        self.assertIn("security.misleading-destructive", codes)

    def test_annotation_stats_and_coverage(self):
        tools = [tool(f"tool_{i}", annotations={}) for i in range(4)]
        report = check_server(make_info(tools))
        self.assertEqual(report.annotation_stats["coveragePct"], 0)
        self.assertIn("security.annotation-coverage",
                      [f.code for f in report.findings])
        self.assertIn("annotations", report.to_dict())

    def test_undocumented_prompt_and_resource(self):
        info = make_info(GOOD, prompts=[{"name": "greet"}],
                         resources=[{"name": "data", "description": "Rows"}])
        codes = [f.code for f in check_server(info).findings]
        self.assertIn("doc.undocumented-prompt", codes)
        self.assertNotIn("doc.undocumented-resource", codes)


class TestCompareToolAndLeaderboardEnv(unittest.TestCase):
    def test_compare_scores_tool(self):
        reply = handle_message({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "compare_scores",
                       "arguments": {"before_tools": BAD, "after_tools": GOOD,
                                     "instructions": "Use tools carefully and "
                                                     "read results first."}}})
        payload = reply["result"]["structuredContent"]
        self.assertGreater(payload["scoreDelta"], 0)
        self.assertFalse(reply["result"]["isError"])

    def test_compare_scores_rejects_bad_input(self):
        reply = handle_message({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "compare_scores",
                       "arguments": {"before_tools": "nope",
                                     "after_tools": GOOD}}})
        self.assertTrue(reply["result"]["isError"])

    def test_leaderboard_env_and_note(self):
        seen = {}

        def fake_fetch(command=None, url=None, timeout=30.0, env=None):
            seen["env"] = env
            return make_info(GOOD)

        rows = score_entries(
            [{"name": "demo", "command": "demo-server",
              "env": {"DEMO_TOKEN": "placeholder"},
              "note": "placeholder credential; tools never invoked"}],
            fetch=fake_fetch)
        self.assertEqual(seen["env"], {"DEMO_TOKEN": "placeholder"})
        markdown = render_leaderboard(rows, generated="2026-12-30")
        self.assertIn("## Notes", markdown)
        self.assertIn("placeholder credential", markdown)

    def test_load_entries_rejects_bad_env(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump([{"name": "x", "command": "x", "env": "nope"}], fh)
            path = fh.name
        self.addCleanup(os.unlink, path)
        with self.assertRaises(ValueError):
            load_entries(path)


if __name__ == "__main__":
    unittest.main()
