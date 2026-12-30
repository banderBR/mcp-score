"""v0.4.0 tests: HTML report rendering and CLI flag."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from mcp_score.checker import CategoryScore, Finding, Report
from mcp_score.cli import main
from mcp_score.html_report import render_html


def sample_report(name="demo-server", findings=None):
    return Report(
        server_name=name,
        server_version="1.0.0",
        transport="stdio",
        protocol_version="2025-03-26",
        tool_count=3,
        prompt_count=0,
        resource_count=1,
        token_estimate=500,
        categories=[
            CategoryScore("Documentation", 24, 30),
            CategoryScore("Schema quality", 20, 25),
            CategoryScore("Security", 27, 30),
            CategoryScore("Spec compliance", 15, 15),
        ],
        findings=findings if findings is not None else [
            Finding("warning", "Documentation", "No server instructions provided."),
            Finding("info", "Security", "Capability: file writing.", tool="write_file"),
        ],
    )


class TestHtmlReport(unittest.TestCase):
    def test_standalone_document(self):
        page = render_html(sample_report(), generated="2026-12-30")
        self.assertTrue(page.startswith("<!DOCTYPE html>"))
        self.assertIn("86/100", page)
        self.assertIn("grade B", page)
        self.assertIn("Documentation", page)
        self.assertIn("No server instructions", page)
        self.assertIn("write_file", page)
        self.assertIn("Generated 2026-12-30", page)
        # No external assets: no scripts, no stylesheets, no remote images.
        self.assertNotIn("<script", page)
        self.assertNotIn("<link", page)
        self.assertNotIn("<img", page)

    def test_server_text_is_escaped(self):
        evil = sample_report(
            name='<script>alert(1)</script>',
            findings=[Finding("error", "Security",
                              '<img src=x onerror=alert(1)>', tool='"><b>')])
        page = render_html(evil)
        self.assertNotIn("<script>alert(1)</script>", page)
        self.assertNotIn("<img src=x", page)
        self.assertIn("&lt;script&gt;", page)

    def test_no_findings(self):
        page = render_html(sample_report(findings=[]))
        self.assertIn("No findings.", page)

    def test_cli_html_writes_file(self):
        fake = os.path.join(os.path.dirname(__file__), "fake_server.py")
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "report.html")
            code = main(["check", "--command", f"{sys.executable} {fake}",
                         "--html", out])
            self.assertEqual(code, 0)
            with open(out, encoding="utf-8") as fh:
                page = fh.read()
            self.assertIn("/100", page)
            self.assertIn("<!DOCTYPE html>", page)


if __name__ == "__main__":
    unittest.main()
