"""v0.9.0 tests: new checker rules, HTML redesign, badge styles, sticky
PR-comment marker, parallel/cached leaderboard with stats, and the two
new serve tools (compare_servers, leaderboard_lookup)."""

import json
import os
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from mcp_score.badge import badge_endpoint, badge_svg
from mcp_score.checker import check_server
from mcp_score.cli import PR_COMMENT_MARKER, render_markdown
from mcp_score.client import ServerInfo
from mcp_score.compare import render_diff_markdown
from mcp_score.html_report import render_html
from mcp_score.leaderboard import (Row, leaderboard_stats, render_leaderboard,
                                   render_leaderboard_html, score_entries)
from mcp_score.server import INSTRUCTIONS, TOOLS, handle_message

FAKE = os.path.join(os.path.dirname(__file__), "fake_server.py")


def tool(name="get_weather", description="Get the current weather for a city, "
         "including temperature and conditions.", annotations=None, props=None,
         required=None, output_schema=True):
    if props is None:
        props = {"city": {"type": "string", "description": "City name.",
                          "examples": ["Riyadh"]}}
    schema = {"type": "object", "properties": props,
              "required": required if required is not None else list(props),
              "additionalProperties": False}
    t = {"name": name, "title": name.replace("_", " ").title(),
         "description": description, "inputSchema": schema,
         "annotations": annotations or {"readOnlyHint": True,
                                        "openWorldHint": False}}
    if output_schema:
        t["outputSchema"] = {"type": "object",
                             "properties": {"ok": {"type": "boolean"}}}
    return t


def info(tools, instructions="Use these tools carefully for the task at hand."):
    return ServerInfo(server_name="test", server_version="1.0",
                      transport="stdio", protocol_version="2025-06-18",
                      instructions=instructions, tools=tools,
                      prompts=[], resources=[], errors=[])


def codes(report):
    return [f.code for f in report.findings]


class TestNewCheckerRules(unittest.TestCase):
    def test_near_duplicate_descriptions(self):
        a = tool("get_weather", "Get the current weather for a city including "
                 "temperature, humidity, wind speed and conditions right now.")
        b = tool("fetch_weather", "Get the current weather for a city including "
                 "temperature, humidity, wind speed and conditions right now please.")
        self.assertIn("doc.near-duplicate-description",
                      codes(check_server(info([a, b]))))

    def test_distinct_descriptions_not_flagged(self):
        a = tool("get_weather")
        b = tool("list_files", "List files in a directory on the local disk, "
                 "with sizes and modification times for each entry found.")
        self.assertNotIn("doc.near-duplicate-description",
                         codes(check_server(info([a, b]))))

    def test_single_value_and_huge_and_mixed_enums(self):
        props = {
            "mode": {"type": "string", "description": "Mode.", "enum": ["only"]},
            "kind": {"type": "string", "description": "Kind.",
                     "enum": [f"v{i}" for i in range(60)]},
            "mixed": {"description": "Mixed.", "enum": ["a", 1, True]},
        }
        found = codes(check_server(info([tool(props=props, required=[])])))
        self.assertIn("schema.single-value-enum", found)
        self.assertIn("schema.huge-enum", found)
        self.assertIn("schema.mixed-type-enum", found)
        self.assertIn("schema.enum-without-type", found)

    def test_boolean_enum_flagged(self):
        props = {"flag": {"type": "boolean", "description": "Flag.",
                          "enum": [True, False]}}
        self.assertIn("schema.boolean-enum",
                      codes(check_server(info([tool(props=props)]))))

    def test_all_required_flagged(self):
        props = {f"p{i}": {"type": "string", "description": f"P{i}.",
                           "examples": ["x"]} for i in range(4)}
        self.assertIn("schema.all-required",
                      codes(check_server(info([tool(props=props)]))))
        self.assertNotIn("schema.all-required",
                         codes(check_server(info([tool(props=props,
                                                       required=["p0"])]))))

    def test_output_schema_findings(self):
        self.assertIn("schema.no-output-schema",
                      codes(check_server(info([tool(output_schema=False)]))))
        empty = tool()
        empty["outputSchema"] = {"type": "object"}
        self.assertIn("schema.empty-output-schema",
                      codes(check_server(info([empty]))))

    def test_no_parameter_examples_info(self):
        props = {f"p{i}": {"type": "string", "description": f"P{i}."}
                 for i in range(5)}
        report = check_server(info([tool(props=props, required=[])]))
        hits = [f for f in report.findings
                if f.code == "doc.no-parameter-examples"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].severity, "info")
        self.assertEqual(hits[0].points, 0)

    def test_self_score_still_100_no_findings(self):
        report = check_server(ServerInfo(
            server_name="mcp-score", server_version="0.9.0", transport="stdio",
            protocol_version="2025-06-18", instructions=INSTRUCTIONS,
            tools=TOOLS, prompts=[], resources=[], errors=[]))
        self.assertEqual((report.score, report.grade), (100, "A"))
        self.assertEqual(report.findings, [])


class TestHtmlRedesign(unittest.TestCase):
    def test_ring_groups_and_dark_mode(self):
        bad = tool("wipe_disk", "Delete everything on the disk permanently "
                   "and without asking anyone first at all.",
                   annotations={"readOnlyHint": True})
        report = check_server(info([bad, tool()]))
        page = render_html(report, generated="2026-12-31")
        self.assertIn('class="ring"', page)
        self.assertIn("stroke-dasharray", page)
        self.assertIn("prefers-color-scheme: dark", page)
        self.assertIn("Errors (", page)
        self.assertIn("How to raise the score", page)
        self.assertIn("annotated", page)
        self.assertNotIn("<script", page)


class TestBadgeStyles(unittest.TestCase):
    def test_styles(self):
        self.assertIn('rx="0"', badge_svg(90, "A", style="flat-square"))
        self.assertIn('height="28"', badge_svg(90, "A", style="for-the-badge"))
        self.assertIn("MCP SCORE", badge_svg(90, "A", style="for-the-badge"))
        self.assertEqual(badge_endpoint(90, "A", style="plastic")["style"],
                         "plastic")
        with self.assertRaises(ValueError):
            badge_svg(90, "A", style="shiny")


class TestStickyMarker(unittest.TestCase):
    def test_markdown_starts_with_marker(self):
        report = check_server(info([tool()]))
        self.assertTrue(render_markdown(report).startswith(PR_COMMENT_MARKER))
        diff = {"before": {"server": "a", "score": 80, "grade": "B"},
                "after": {"server": "a", "score": 85, "grade": "B"},
                "scoreDelta": 5, "categories": [], "toolsDelta": 0,
                "tokenDelta": 0, "findingsAdded": [], "findingsResolved": []}
        self.assertTrue(render_diff_markdown(diff).startswith(PR_COMMENT_MARKER))


class TestLeaderboardV09(unittest.TestCase):
    def test_stats_and_render(self):
        rows = [Row(name="a", score=90, grade="A", tools=2, token_estimate=100,
                    top_fix="+~3 pts: Add instructions"),
                Row(name="b", score=50, grade="F", tools=9, token_estimate=900,
                    top_fix="+~9 pts: Annotate tools"),
                Row(name="c", error="boom")]
        stats = leaderboard_stats(rows)
        self.assertEqual((stats["audited"], stats["scored"], stats["failed"]),
                         (3, 2, 1))
        self.assertEqual(stats["median"], 70)
        self.assertEqual(stats["distribution"]["A"], 1)
        md = render_leaderboard(rows, generated="2026-12-31")
        self.assertIn("3 servers audited live", md)
        self.assertIn("Median **70**", md)
        self.assertIn("Biggest single win", md)
        page = render_leaderboard_html(rows, generated="2026-12-31")
        self.assertIn("card-num", page)
        self.assertIn("Top fix", page)

    def test_parallel_preserves_order(self):
        lock = threading.Lock()
        active = {"now": 0, "peak": 0}

        def slow_fetch(command=None, url=None, timeout=30, env=None):
            with lock:
                active["now"] += 1
                active["peak"] = max(active["peak"], active["now"])
            time.sleep(0.05)
            with lock:
                active["now"] -= 1
            return info([tool()])

        entries = [{"name": f"s{i}", "command": f"run {i}"} for i in range(8)]
        rows = score_entries(entries, fetch=slow_fetch, jobs=4)
        self.assertEqual([r.name for r in rows], [f"s{i}" for i in range(8)])
        self.assertGreater(active["peak"], 1)

    def test_cache_reuse_and_refresh(self):
        calls = {"n": 0}

        def counting_fetch(command=None, url=None, timeout=30, env=None):
            calls["n"] += 1
            return info([tool()])

        entries = [{"name": "s", "command": "run s",
                    "env": {"API_KEY": "placeholder"}}]
        with tempfile.TemporaryDirectory() as tmp:
            score_entries(entries, fetch=counting_fetch, cache_dir=tmp)
            rows = score_entries(entries, fetch=counting_fetch, cache_dir=tmp)
            self.assertEqual(calls["n"], 1)
            self.assertIsNotNone(rows[0].score)
            score_entries(entries, fetch=counting_fetch, cache_dir=tmp,
                          refresh=True)
            self.assertEqual(calls["n"], 2)
            # No credential value in any cache filename or content.
            for filename in os.listdir(tmp):
                self.assertNotIn("placeholder", filename)
                with open(os.path.join(tmp, filename)) as fh:
                    self.assertNotIn("placeholder", fh.read())


class TestServeV09(unittest.TestCase):
    def call(self, name, arguments):
        reply = handle_message({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                "params": {"name": name, "arguments": arguments}})
        return reply["result"]

    def test_leaderboard_lookup_summary_and_match(self):
        result = self.call("leaderboard_lookup", {})
        payload = result["structuredContent"]
        self.assertTrue(payload["found"])
        self.assertGreater(payload["summary"]["servers"], 50)
        result = self.call("leaderboard_lookup", {"name": "filesystem"})
        payload = result["structuredContent"]
        self.assertTrue(payload["found"])
        self.assertIn("filesystem", payload["results"][0]["name"])
        result = self.call("leaderboard_lookup", {"name": "no-such-server-xyz"})
        self.assertFalse(result["structuredContent"]["found"])
        result = self.call("leaderboard_lookup", {"limit": 99})
        self.assertTrue(result["isError"])

    def test_compare_servers_live(self):
        result = self.call("compare_servers", {
            "command_a": f"{sys.executable} {FAKE}",
            "command_b": f"{sys.executable} {FAKE}",
        })
        payload = result["structuredContent"]
        self.assertEqual(payload["scoreDelta"], 0)
        self.assertEqual(payload["leader"], "tie")

    def test_compare_servers_validation(self):
        result = self.call("compare_servers", {"command_a": "x"})
        self.assertTrue(result["isError"])


if __name__ == "__main__":
    unittest.main()


class TestRobustnessV09(unittest.TestCase):
    def test_leaderboard_survives_unexpected_fetch_error(self):
        def boom(command=None, url=None, timeout=30, env=None):
            raise RuntimeError("kaboom")
        rows = score_entries([{"name": "x", "command": "run x"}], fetch=boom)
        self.assertIsNone(rows[0].score)
        self.assertIn("kaboom", rows[0].error)


class TestRobustnessV10(unittest.TestCase):
    """Bug-hunt regressions: malformed tools and huge tool lists."""

    def test_malformed_tools_do_not_crash(self):
        info = ServerInfo(server_name="x", transport="stdio",
                          protocol_version="2025-03-26",
                          instructions="guidance",
                          tools=[None, 42, "bad", {}])
        report = check_server(info)
        self.assertGreaterEqual(report.score, 0)

    def test_huge_tool_list_is_fast(self):
        import time
        tools = [{"name": f"t{i}",
                  "description": f"Does thing {i} well and safely for users everywhere.",
                  "inputSchema": {"type": "object", "properties": {
                      "q": {"type": "string", "description": "query"}}},
                  "annotations": {"readOnlyHint": True}} for i in range(5000)]
        info = ServerInfo(server_name="x", transport="stdio",
                          protocol_version="2025-03-26",
                          instructions="guidance", tools=tools)
        start = time.time()
        report = check_server(info)
        self.assertLess(time.time() - start, 10)
        self.assertGreater(report.score, 0)
