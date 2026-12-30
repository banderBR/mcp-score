"""CI-native report formats: SARIF (GitHub code scanning) and JUnit XML.

Both render from a checker Report, zero dependencies. Findings have no
source file — they describe a running server's declarations — so SARIF
results point at a synthetic artifact named after the server, with the
tool name in logicalLocations. That is enough for GitHub code scanning
to list, group, and track them by rule code across runs.
"""

from __future__ import annotations

import json
import re
from xml.sax.saxutils import escape, quoteattr

from . import __version__
from .checker import Report

_SARIF_LEVEL = {"error": "error", "warning": "warning", "info": "note"}


def _artifact_uri(report: Report) -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", report.server_name).strip("-") or "server"
    return f"{slug}.mcp.json"


def render_sarif(report: Report) -> str:
    """SARIF 2.1.0 log: one rule per finding code, one result per finding."""
    rules: dict[str, dict] = {}
    results = []
    for f in report.findings:
        code = f.code or f"mcp-score.{f.category}"
        if code not in rules:
            rules[code] = {
                "id": code,
                "name": "".join(part.capitalize()
                                for part in re.split(r"[^A-Za-z0-9]+", code) if part),
                "shortDescription": {"text": f.fix or f.message},
                "fullDescription": {"text": f.fix or f.message},
                "defaultConfiguration": {"level": _SARIF_LEVEL.get(f.severity, "warning")},
                "properties": {"category": f.category, "tags": ["mcp", f.category]},
            }
        location = {
            "physicalLocation": {
                "artifactLocation": {"uri": _artifact_uri(report)},
                "region": {"startLine": 1},
            }
        }
        if f.tool:
            location["logicalLocations"] = [
                {"name": f.tool, "kind": "function",
                 "fullyQualifiedName": f"{report.server_name}/{f.tool}"}]
        results.append({
            "ruleId": code,
            "level": _SARIF_LEVEL.get(f.severity, "warning"),
            "message": {"text": (f"[{f.tool}] " if f.tool else "") + f.message},
            "locations": [location],
            "partialFingerprints": {
                "mcpScore/v1": f"{code}:{f.tool}:{f.message}"[:200]},
            "properties": {"points": round(f.points, 2), "fix": f.fix},
        })
    log = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {
                "name": "MCP Score",
                "version": __version__,
                "informationUri": "https://github.com/banderBR/mcp-score",
                "rules": sorted(rules.values(), key=lambda r: r["id"]),
            }},
            "results": results,
            "properties": {
                "server": report.server_name,
                "serverVersion": report.server_version,
                "score": report.score,
                "grade": report.grade,
                "tokenEstimate": report.token_estimate,
            },
        }],
    }
    return json.dumps(log, indent=2, ensure_ascii=False) + "\n"


def render_junit(report: Report, min_score: int | None = None) -> str:
    """JUnit XML: error findings fail, warnings are skipped, plus a score gate case."""
    cases: list[str] = []
    failures = skipped = 0
    gate_failed = min_score is not None and report.score < min_score
    cases.append(
        f'  <testcase classname="mcp-score" name="score {report.score}/100 '
        f'(grade {report.grade}){"" if min_score is None else f" >= {min_score}"}">'
        + (f'\n    <failure message={quoteattr(f"score {report.score} is below min-score {min_score}")}/>'
           f'\n  </testcase>' if gate_failed else "</testcase>"))
    failures += 1 if gate_failed else 0
    for f in report.findings:
        if f.severity == "info":
            continue
        name = f"{f.code or f.category}" + (f" [{f.tool}]" if f.tool else "")
        if f.severity == "error":
            failures += 1
            cases.append(
                f'  <testcase classname="mcp-score.{escape(f.category)}" '
                f'name={quoteattr(name)}>\n'
                f'    <failure message={quoteattr(f.message)}>{escape(f.fix)}</failure>\n'
                "  </testcase>")
        else:
            skipped += 1
            cases.append(
                f'  <testcase classname="mcp-score.{escape(f.category)}" '
                f'name={quoteattr(name)}>\n'
                f'    <skipped message={quoteattr(f.message)}/>\n'
                "  </testcase>")
    total = len(cases)
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             f'<testsuite name="mcp-score" tests="{total}" failures="{failures}" '
             f'errors="0" skipped="{skipped}">',
             f'  <properties><property name="server" value={quoteattr(report.server_name)}/>'
             f'<property name="score" value="{report.score}"/>'
             f'<property name="grade" value="{report.grade}"/></properties>',
             *cases,
             "</testsuite>"]
    return "\n".join(lines) + "\n"
