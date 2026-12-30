"""v0.7.0 tests: init scaffold, SARIF/JUnit, watch, new checker rules, HTML board."""

import io
import json
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from mcp_score.checker import check_server  # noqa: E402
from mcp_score.cli import main  # noqa: E402
from mcp_score.client import ServerInfo  # noqa: E402
from mcp_score.leaderboard import Row, render_leaderboard_html  # noqa: E402
from mcp_score.outputs import render_junit, render_sarif  # noqa: E402
from mcp_score.scaffold import init_repo  # noqa: E402
from mcp_score.watch import changed, snapshot, watch  # noqa: E402

FAKE = os.path.join(os.path.dirname(__file__), "fake_server.py")


def make_info(tools, **kw):
    defaults = dict(server_name="test", server_version="1.0", transport="stdio",
                    protocol_version="2025-03-26", tools=tools, prompts=[],
                    resources=[], instructions="Use these tools carefully please, "
                    "they are documented for agents.", errors=[])
    defaults.update(kw)
    return ServerInfo(**defaults)


def tool(name="get_weather", props=None, required=None, **kw):
    schema = {"type": "object", "properties": props or {},
              "additionalProperties": False}
    if required is not None:
        schema["required"] = required
    base = {"name": name, "title": name.replace("_", " ").title(),
            "description": "Gets the weather for a city and returns a short "
                           "forecast summary for the next days.",
            "inputSchema": schema,
            "annotations": {"readOnlyHint": True, "openWorldHint": True}}
    base.update(kw)
    return base


def codes(report):
    return {f.code for f in report.findings}


class InitTests(unittest.TestCase):
    def test_init_creates_and_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = init_repo(tmp, command="node dist/index.js", min_score=75)
            self.assertEqual(len(result["created"]), 2)
            with open(os.path.join(tmp, "mcp-score.toml")) as fh:
                self.assertIn("min-score = 75", fh.read())
            workflow = os.path.join(tmp, ".github", "workflows", "mcp-score.yml")
            with open(workflow) as fh:
                content = fh.read()
            self.assertIn("banderBR/mcp-score@v1", content)
            self.assertIn('command: "node dist/index.js"', content)
            self.assertIn("mcp-score-badge.svg", result["badge"])
            again = init_repo(tmp)
            self.assertEqual(again["created"], [])
            self.assertEqual(len(again["skipped"]), 2)
            forced = init_repo(tmp, force=True)
            self.assertEqual(len(forced["created"]), 2)

    def test_cli_init(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            with redirect_stdout(out):
                rc = main(["init", "--dir", tmp, "--command", "python -m srv"])
            self.assertEqual(rc, 0)
            self.assertIn("created mcp-score.toml", out.getvalue())
            self.assertTrue(os.path.exists(
                os.path.join(tmp, ".github", "workflows", "mcp-score.yml")))


class OutputFormatTests(unittest.TestCase):
    def _report(self):
        bad = tool(name="wipe_all", title="",
                   description="Deletes everything permanently and immediately.",
                   annotations={})
        return check_server(make_info([bad], instructions=""))

    def test_sarif_structure(self):
        log = json.loads(render_sarif(self._report()))
        self.assertEqual(log["version"], "2.1.0")
        run = log["runs"][0]
        self.assertEqual(run["tool"]["driver"]["name"], "MCP Score")
        self.assertIn("score", run["properties"])
        rule_ids = {r["id"] for r in run["tool"]["driver"]["rules"]}
        self.assertTrue(run["results"])
        for result in run["results"]:
            self.assertIn(result["ruleId"], rule_ids)
            self.assertIn(result["level"], {"error", "warning", "note"})
            uri = result["locations"][0]["physicalLocation"]["artifactLocation"]["uri"]
            self.assertTrue(uri.endswith(".mcp.json"))

    def test_junit_structure_and_gate(self):
        report = self._report()
        root = ET.fromstring(render_junit(report, min_score=101))
        self.assertEqual(root.tag, "testsuite")
        self.assertGreaterEqual(int(root.get("failures")), 1)
        self.assertEqual(int(root.get("tests")),
                         len(root.findall("testcase")))
        passing = ET.fromstring(render_junit(report, min_score=0))
        gate = passing.findall("testcase")[0]
        self.assertIsNone(gate.find("failure"))

    def test_cli_sarif_junit_with_json_stdout_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            sarif = os.path.join(tmp, "r.sarif")
            junit = os.path.join(tmp, "r.xml")
            out = io.StringIO()
            with redirect_stdout(out):
                rc = main(["check", "--command", f"{sys.executable} {FAKE}",
                           "--json", "--sarif", sarif, "--junit", junit])
            self.assertEqual(rc, 0)
            payload = json.loads(out.getvalue())  # stdout stays pure JSON
            self.assertIn("score", payload)
            self.assertEqual(json.load(open(sarif))["version"], "2.1.0")
            self.assertEqual(ET.parse(junit).getroot().tag, "testsuite")


class WatchTests(unittest.TestCase):
    def test_snapshot_and_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.py")
            open(path, "w").write("x = 1\n")
            before = snapshot([tmp])
            self.assertEqual(changed(before, snapshot([tmp])), [])
            os.utime(path, (before[path] + 10, before[path] + 10))
            self.assertEqual(changed(before, snapshot([tmp])), [path])
            other = os.path.join(tmp, "b.py")
            open(other, "w").write("y = 2\n")
            self.assertIn(other, changed(before, snapshot([tmp])))

    def test_watch_runs_on_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.py")
            open(path, "w").write("x = 1\n")
            runs = []

            def run(diff):
                runs.append(diff)
                if len(runs) == 1:  # simulate an edit after the first run
                    stamp = os.path.getmtime(path) + 10
                    os.utime(path, (stamp, stamp))

            count = watch([tmp], run, interval=0, max_runs=2,
                          sleep=lambda _s: None)
            self.assertEqual(count, 2)
            self.assertEqual(runs[0], [])
            self.assertEqual(runs[1], [path])


class NewRuleTests(unittest.TestCase):
    def test_default_type_mismatch_and_not_in_enum(self):
        props = {"count": {"type": "integer", "default": "three",
                           "description": "How many."},
                 "mode": {"type": "string", "enum": ["fast", "slow"],
                          "default": "medium", "description": "Mode."},
                 "flag": {"type": "boolean", "default": 1,
                          "description": "Flag."}}
        report = check_server(make_info([tool(props=props)]))
        self.assertIn("schema.default-type-mismatch", codes(report))
        self.assertIn("schema.default-not-in-enum", codes(report))

    def test_enum_case_duplicate(self):
        props = {"mode": {"type": "string", "enum": ["Fast", "fast"],
                          "description": "Mode."}}
        report = check_server(make_info([tool(props=props)]))
        self.assertIn("schema.enum-case-duplicate", codes(report))
        self.assertNotIn("schema.duplicate-enum", codes(report))

    def test_required_with_default_and_bad_param_name(self):
        props = {"city name": {"type": "string", "default": "Riyadh",
                               "description": "City."}}
        report = check_server(make_info(
            [tool(props=props, required=["city name"])]))
        self.assertIn("schema.required-with-default", codes(report))
        self.assertIn("schema.bad-parameter-name", codes(report))

    def test_mixed_naming_and_missing_title(self):
        tools = [tool(name="get_weather"), tool(name="fetchForecast", title="")]
        report = check_server(make_info(tools))
        self.assertIn("spec.mixed-naming", codes(report))
        self.assertIn("doc.no-title", codes(report))

    def test_clean_tool_has_no_new_findings(self):
        props = {"city": {"type": "string", "description": "City name.",
                          "examples": ["Riyadh"]},
                 "days": {"type": "integer", "default": 3,
                          "description": "Forecast days."}}
        report = check_server(make_info([tool(props=props, required=["city"])]))
        new_codes = {"schema.default-type-mismatch", "schema.default-not-in-enum",
                     "schema.enum-case-duplicate", "schema.required-with-default",
                     "schema.bad-parameter-name", "spec.mixed-naming",
                     "doc.no-title"}
        self.assertFalse(codes(report) & new_codes, codes(report))


class LeaderboardHtmlTests(unittest.TestCase):
    def test_html_escapes_and_ranks(self):
        rows = [Row(name="<script>x</script>", score=50, grade="F", tools=1),
                Row(name="good", score=95, grade="A", tools=2,
                    homepage="https://example.com"),
                Row(name="broken", error="boom <b>")]
        page = render_leaderboard_html(rows, generated="2026-12-30")
        self.assertNotIn("<script>x</script>", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertLess(page.index("good"), page.index("script"))
        self.assertIn("Could not be audited", page)
        self.assertIn("boom &lt;b&gt;", page)
        self.assertNotIn("<script", page.replace("&lt;script", ""))


if __name__ == "__main__":
    unittest.main()
