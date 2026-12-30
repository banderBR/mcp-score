"""Tests for v0.3.0: new checker rules, server.json, Action install path."""

import copy
import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import mcp_score  # noqa: E402
from mcp_score.checker import check_server  # noqa: E402
from mcp_score.client import ServerInfo  # noqa: E402
from mcp_score.server import TOOLS  # noqa: E402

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


def messages(report):
    return [f.message for f in report.findings]


class TestNewCheckerRules(unittest.TestCase):
    def test_duplicate_descriptions_flagged(self):
        twin = copy.deepcopy(GOOD_TOOL)
        twin["name"] = "find_documents"
        report = check_server(make_info([GOOD_TOOL, twin]))
        self.assertTrue(any("identical description" in m for m in messages(report)))

    def test_distinct_descriptions_not_flagged(self):
        other = copy.deepcopy(GOOD_TOOL)
        other["name"] = "get_document"
        other["description"] = "Fetch one document by id. Read-only; returns full text."
        report = check_server(make_info([GOOD_TOOL, other]))
        self.assertFalse(any("identical description" in m for m in messages(report)))

    def test_bloated_description_flagged(self):
        tool = copy.deepcopy(GOOD_TOOL)
        tool["description"] = "Search documents. " + ("Detail. " * 300)
        report = check_server(make_info([tool]))
        self.assertTrue(any("context" in m for m in messages(report)))

    def test_array_without_items_flagged(self):
        tool = copy.deepcopy(GOOD_TOOL)
        tool["inputSchema"]["properties"]["tags"] = {
            "type": "array", "description": "Tags to filter by"}
        report = check_server(make_info([tool]))
        self.assertTrue(any("'items'" in m for m in messages(report)))

    def test_array_with_items_not_flagged(self):
        tool = copy.deepcopy(GOOD_TOOL)
        tool["inputSchema"]["properties"]["tags"] = {
            "type": "array", "description": "Tags to filter by",
            "items": {"type": "string"}}
        report = check_server(make_info([tool]))
        self.assertFalse(any("'items'" in m for m in messages(report)))

    def test_duplicate_enum_values_flagged(self):
        tool = copy.deepcopy(GOOD_TOOL)
        tool["inputSchema"]["properties"]["mode"] = {
            "type": "string", "description": "Search mode",
            "enum": ["fast", "deep", "fast"]}
        report = check_server(make_info([tool]))
        self.assertTrue(any("duplicate values in its enum" in m
                            for m in messages(report)))

    def test_self_score_still_100(self):
        report = check_server(make_info(
            TOOLS, server_name="mcp-score", server_version=mcp_score.__version__,
            instructions="Use score_server to audit a server, or score_tools "
                         "to audit a raw tool list. Both return a score out of 100."))
        self.assertEqual(report.score, 100, messages(report))


class TestRegistryManifest(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(ROOT, "server.json"), encoding="utf-8") as fh:
            self.manifest = json.load(fh)

    def test_required_fields_and_constraints(self):
        m = self.manifest
        self.assertRegex(m["name"], r"^[a-zA-Z0-9.-]+/[a-zA-Z0-9._-]+$")
        self.assertTrue(m["name"].startswith("io.github.banderBR/"))
        self.assertLessEqual(len(m["description"]), 100)
        self.assertEqual(m["version"], mcp_score.__version__)
        pkg = m["packages"][0]
        self.assertEqual(pkg["registryType"], "pypi")
        self.assertEqual(pkg["identifier"], "mcp-score")
        self.assertEqual(pkg["version"], mcp_score.__version__)
        self.assertEqual(pkg["transport"]["type"], "stdio")
        self.assertIn({"type": "positional", "value": "serve"},
                      pkg["packageArguments"])

    def test_readme_mcp_name_marker_matches(self):
        with open(os.path.join(ROOT, "README.md"), encoding="utf-8") as fh:
            readme = fh.read()
        self.assertIn(f"mcp-name: {self.manifest['name']}", readme)


class TestActionAndDocs(unittest.TestCase):
    def test_action_installs_from_own_checkout(self):
        with open(os.path.join(ROOT, "action.yml"), encoding="utf-8") as fh:
            action = fh.read()
        self.assertIn("github.action_path", action)
        self.assertNotIn("pip install --quiet mcp-score", action)

    def test_version_consistent(self):
        with open(os.path.join(ROOT, "pyproject.toml"), encoding="utf-8") as fh:
            pyproject = fh.read()
        match = re.search(r'^version = "([^"]+)"', pyproject, re.M)
        self.assertEqual(match.group(1), mcp_score.__version__)
        self.assertEqual(mcp_score.__version__, "0.3.0")


if __name__ == "__main__":
    unittest.main()
