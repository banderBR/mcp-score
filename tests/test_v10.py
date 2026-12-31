"""v0.10.0 tests: `mcp-score plan` — Now/Next/Later grouping, effort
estimates, drafted example fixes/snippets, projected scores, the
sanitized tools snapshot, and CLI --from-report / live / --json /
--markdown."""

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from mcp_score import __version__, build_plan
from mcp_score.checker import check_server
from mcp_score.cli import main
from mcp_score.client import ServerInfo
from mcp_score.plan import infer_annotations, render_plan_markdown, render_plan_text

FAKE = os.path.join(os.path.dirname(__file__), "fake_server.py")
ROOT = os.path.join(os.path.dirname(__file__), "..")


def finding(code, points, severity="warning", tool="some_tool", fix=None,
            message=""):
    return {"severity": severity, "category": code.split(".")[0],
            "tool": tool, "message": message, "code": code,
            "points": points, "fix": fix or f"Fix {code}."}


def report_dict(findings, score=70):
    return {"schemaVersion": "1",
            "server": {"name": "demo", "version": "1.0",
                       "transport": "stdio", "protocolVersion": "2025-06-18"},
            "counts": {"tools": 3, "prompts": 0, "resources": 0},
            "score": score, "grade": "C", "tokenEstimate": 100,
            "categories": [], "findings": findings, "suggestions": []}


def info(tools, instructions="Use these tools carefully for the task."):
    return ServerInfo(server_name="test", server_version="1.0",
                      transport="stdio", protocol_version="2025-06-18",
                      instructions=instructions, tools=tools,
                      prompts=[], resources=[], errors=[])


def group(plan, name):
    return next(g for g in plan["groups"] if g["name"] == name)


def item_with_code(plan, code):
    for g in plan["groups"]:
        for item in g["items"]:
            if code in item["codes"]:
                return item
    raise AssertionError(f"no plan item for {code}")


class TestGrouping(unittest.TestCase):
    def test_now_next_later_rules(self):
        plan = build_plan(report_dict([
            finding("doc.no-description", 0.5, severity="error"),
            finding("security.unconstrained-url", 0.5, severity="info"),
            finding("schema.no-output-schema", 3.0),
            finding("schema.duplicate-enum", 0.5),
            finding("doc.no-title", 0, severity="info"),
        ]))
        now = {i["codes"][0] for i in group(plan, "now")["items"]}
        self.assertEqual(now, {"doc.no-description",
                               "security.unconstrained-url",
                               "schema.no-output-schema"})
        self.assertEqual([i["codes"][0] for i in group(plan, "next")["items"]],
                         ["schema.duplicate-enum"])
        self.assertEqual([i["codes"][0] for i in group(plan, "later")["items"]],
                         ["doc.no-title"])
        for g in plan["groups"]:
            for item in g["items"]:
                self.assertEqual(item["group"], g["name"])
                self.assertTrue(item["title"])
                self.assertIn("effort_minutes", item)
                self.assertTrue(item["example"])

    def test_projected_scores_cumulative_and_capped(self):
        plan = build_plan(report_dict([
            finding("doc.no-description", 5, severity="error"),
            finding("schema.duplicate-enum", 1),
            finding("doc.no-title", 0, severity="info"),
        ], score=98))
        self.assertEqual(group(plan, "now")["projected_score"], 100)
        self.assertEqual(group(plan, "next")["projected_score"], 100)
        self.assertEqual(plan["projected_score"], 100)

    def test_projected_adds_group_points(self):
        plan = build_plan(report_dict([
            finding("doc.no-instructions", 6),
            finding("schema.duplicate-enum", 1),
        ], score=70))
        self.assertEqual(group(plan, "now")["projected_score"], 76)
        self.assertEqual(group(plan, "next")["projected_score"], 77)
        self.assertEqual(plan["projected_score"], 77)

    def test_suggestions_only_dict(self):
        data = report_dict([], score=80)
        data["suggestions"] = [{"fix": "Add descriptions.", "points": 4,
                                "count": 2, "tools": ["a", "b"],
                                "codes": ["doc.no-description"]}]
        plan = build_plan(data)
        item = group(plan, "now")["items"][0]
        self.assertEqual(item["count"], 2)
        self.assertEqual(item["tools"], ["a", "b"])
        self.assertEqual(plan["projected_score"], 84)


class TestEffort(unittest.TestCase):
    def test_effort_per_family_times_count(self):
        plan = build_plan(report_dict(
            [finding("doc.no-title", 0, severity="info", tool=f"t{i}",
                     fix="Add titles.") for i in range(3)] +
            [finding("security.injection", 5, severity="error")]))
        self.assertEqual(item_with_code(plan, "doc.no-title")["effort_minutes"], 3)
        self.assertEqual(
            item_with_code(plan, "security.injection")["effort_minutes"], 15)

    def test_effort_capped(self):
        plan = build_plan(report_dict([
            finding("doc.undocumented-parameter", 0.01, severity="info",
                    tool=f"t{i}", fix="Describe params.",
                    message="Parameter 'x' has no description.")
            for i in range(500)]))
        item = item_with_code(plan, "doc.undocumented-parameter")
        self.assertEqual(item["count"], 500)
        self.assertEqual(item["effort_minutes"], 240)


class TestExamplesAndSnippets(unittest.TestCase):
    def test_description_snippet_uses_tool_name_and_params(self):
        tool = {"name": "delete_file",
                "inputSchema": {"type": "object", "properties": {
                    "path": {"type": "string", "description": "File path."}},
                    "required": ["path"], "additionalProperties": False},
                "annotations": {"destructiveHint": True}}
        plan = build_plan(check_server(info([tool])))
        item = item_with_code(plan, "doc.no-description")
        self.assertEqual(item["snippet"]["name"], "delete_file")
        self.assertIn("Delete file", item["snippet"]["description"])
        self.assertIn("path", item["snippet"]["description"])
        self.assertGreaterEqual(len(item["snippet"]["description"]), 40)

    def test_annotation_inference_danger_and_read(self):
        danger = infer_annotations(None, "delete_file")
        self.assertTrue(danger["destructiveHint"])
        self.assertFalse(danger["readOnlyHint"])
        reader = infer_annotations(None, "fetch_url")
        self.assertTrue(reader["readOnlyHint"])
        self.assertTrue(reader["openWorldHint"])
        self.assertFalse(reader["destructiveHint"])

    def test_annotation_snippet_for_unannotated_dangerous_tool(self):
        tool = {"name": "delete_file",
                "description": "Delete a file from disk permanently. "
                               "Use only when the user asked to remove it.",
                "inputSchema": {"type": "object", "properties": {
                    "path": {"type": "string", "description": "File path."}},
                    "required": ["path"], "additionalProperties": False}}
        plan = build_plan(check_server(info([tool])))
        item = item_with_code(plan, "schema.no-annotations")
        self.assertTrue(item["snippet"]["annotations"]["destructiveHint"])
        self.assertFalse(item["snippet"]["annotations"]["readOnlyHint"])

    def test_misleading_readonly_snippet_corrects_hint(self):
        plan = build_plan(report_dict([
            finding("security.misleading-readonly", 4, severity="error",
                    tool="delete_file")]))
        item = item_with_code(plan, "security.misleading-readonly")
        self.assertFalse(item["snippet"]["annotations"]["readOnlyHint"])
        self.assertTrue(item["snippet"]["annotations"]["destructiveHint"])

    def test_param_snippet_from_report_message(self):
        plan = build_plan(report_dict([
            finding("doc.undocumented-parameter", 1, severity="info",
                    tool="search", message="Parameter 'limit' has no description.")]))
        item = item_with_code(plan, "doc.undocumented-parameter")
        props = item["snippet"]["inputSchema"]["properties"]
        self.assertEqual(props["limit"]["type"], "integer")
        self.assertIn("TODO", props["limit"]["description"])
        self.assertIn("limit", item["example"])

    def test_param_snippet_keeps_known_type_from_snapshot(self):
        tool = {"name": "search",
                "description": "Search the store by keyword and return "
                               "matching titles. Read-only.",
                "title": "Search",
                "inputSchema": {"type": "object", "properties": {
                    "query": {"type": "string"}},
                    "required": ["query"], "additionalProperties": False},
                "annotations": {"readOnlyHint": True}}
        plan = build_plan(check_server(info([tool])))
        item = item_with_code(plan, "doc.undocumented-parameter")
        props = item["snippet"]["inputSchema"]["properties"]
        self.assertEqual(props["query"]["type"], "string")


class TestSnapshot(unittest.TestCase):
    def test_snapshot_sanitized_and_not_in_to_dict(self):
        tool = {"name": "search", "description": "Search things thoroughly "
                "and return matching results to the caller.",
                "inputSchema": {"type": "object", "properties": {
                    "api_key": {"type": "string", "description": "Key.",
                                "default": "sk-" + "x" * 24,
                                "examples": ["sk-" + "y" * 24]}},
                    "required": ["api_key"]},
                "annotations": {"readOnlyHint": True, "custom": "drop me"}}
        report = check_server(info([tool]))
        snap = report.tools_snapshot[0]
        self.assertEqual(snap["params"][0]["name"], "api_key")
        self.assertNotIn("sk-", json.dumps(snap))
        self.assertNotIn("custom", snap["annotations"])
        data = report.to_dict()
        self.assertNotIn("tools", data)
        self.assertEqual(data["schemaVersion"], "1")


class TestCliPlan(unittest.TestCase):
    def run_cli(self, argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(argv)
        return code, out.getvalue()

    def write_report(self, tmp):
        path = os.path.join(tmp, "report.json")
        data = report_dict([
            finding("doc.no-description", 9, severity="error", tool="delete_file"),
            finding("doc.no-title", 0, severity="info", tool="delete_file"),
        ], score=60)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        return path

    def test_from_report_text_json_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self.write_report(tmp)
            code, out = self.run_cli(["plan", "--from-report", path])
            self.assertEqual(code, 0)
            self.assertIn("score now: 60/100", out)
            self.assertIn("Now", out)
            self.assertIn("projected score after: 69/100", out)
            self.assertIn('"name": "delete_file"', out)

            code, out = self.run_cli(["plan", "--from-report", path, "--json"])
            self.assertEqual(code, 0)
            plan = json.loads(out)
            self.assertEqual([g["name"] for g in plan["groups"]],
                             ["now", "next", "later"])
            self.assertEqual(plan["score"], 60)
            self.assertEqual(plan["projected_score"], 69)
            item = group(plan, "now")["items"][0]
            for key in ("title", "points", "count", "tools", "codes",
                        "effort_minutes", "example", "snippet"):
                self.assertIn(key, item)

            code, out = self.run_cli(
                ["plan", "--from-report", path, "--markdown"])
            self.assertEqual(code, 0)
            self.assertIn("- [ ]", out)
            self.assertIn("```json", out)
            self.assertIn("### Later", out)

    def test_live_fake_server(self):
        code, out = self.run_cli(
            ["plan", "--command", f"{sys.executable} {FAKE} bad"])
        self.assertEqual(code, 0)
        self.assertIn("MCP Score plan — fake-bad", out)
        self.assertIn("Now", out)
        self.assertIn("Later", out)

    def test_plan_requires_target(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["plan"]), 1)
            self.assertEqual(main(["plan", "--from-report", "x.json",
                                   "--url", "https://example.com/mcp"]), 1)

    def test_render_empty_plan(self):
        plan = build_plan(report_dict([], score=100))
        self.assertIn("Nothing to fix", render_plan_text(plan))
        self.assertIn("Nothing to fix", render_plan_markdown(plan))
        self.assertEqual(plan["projected_score"], 100)


class TestVersion(unittest.TestCase):
    def test_version_bumped_everywhere(self):
        self.assertEqual(__version__, "0.10.0")
        with open(os.path.join(ROOT, "pyproject.toml")) as fh:
            self.assertIn('version = "0.10.0"', fh.read())
        with open(os.path.join(ROOT, "server.json")) as fh:
            server = json.load(fh)
        self.assertEqual(server["version"], "0.10.0")
        self.assertEqual(server["packages"][0]["version"], "0.10.0")


if __name__ == "__main__":
    unittest.main()
