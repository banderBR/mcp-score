"""Compare two MCP Score reports: what changed, per category and finding.

Used by ``mcp-score diff`` to catch score regressions in CI: commit a
baseline ``check --json`` report, then diff every new audit against it.

Inputs are report dicts as produced by ``Report.to_dict()`` (or loaded from
a saved JSON file). Pure functions, zero dependencies.
"""

from __future__ import annotations

import json


def load_report(path: str) -> dict:
    """Load a saved ``mcp-score check --json`` report, validating its shape."""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict) or "score" not in data or "categories" not in data:
        raise ValueError(f"{path} is not an MCP Score JSON report "
                         "(save one with: mcp-score check --json > report.json)")
    return data


def _finding_key(finding: dict) -> tuple:
    # Rule code + tool identifies "the same problem" across versions even
    # when the message wording (counts, names) shifts a little.
    return (finding.get("code", ""), finding.get("tool", ""),
            finding.get("message", "") if not finding.get("code") else "")


def _summarize_findings(findings: list[dict]) -> list[dict]:
    return [
        {"severity": f.get("severity", ""), "code": f.get("code", ""),
         "tool": f.get("tool", ""), "message": f.get("message", "")}
        for f in findings
    ]


def compare_reports(before: dict, after: dict) -> dict:
    """Delta between two report dicts. Positive scoreDelta = improvement."""
    before_cats = {c["name"]: c for c in before.get("categories", [])}
    after_cats = {c["name"]: c for c in after.get("categories", [])}
    categories = []
    for name in list(before_cats) + [n for n in after_cats if n not in before_cats]:
        b = before_cats.get(name, {"earned": 0, "possible": 0})
        a = after_cats.get(name, {"earned": 0, "possible": 0})
        categories.append({
            "name": name,
            "before": b["earned"], "after": a["earned"],
            "possible": a["possible"] or b["possible"],
            "delta": round(a["earned"] - b["earned"], 1),
        })

    before_keys = {_finding_key(f): f for f in before.get("findings", [])}
    after_keys = {_finding_key(f): f for f in after.get("findings", [])}
    added = [after_keys[k] for k in after_keys if k not in before_keys]
    resolved = [before_keys[k] for k in before_keys if k not in after_keys]

    def server_label(report: dict) -> str:
        server = report.get("server") or {}
        return f"{server.get('name', '?')} {server.get('version', '')}".strip()

    return {
        "before": {"server": server_label(before), "score": before["score"],
                   "grade": before.get("grade", "")},
        "after": {"server": server_label(after), "score": after["score"],
                  "grade": after.get("grade", "")},
        "scoreDelta": after["score"] - before["score"],
        "categories": categories,
        "toolsDelta": (after.get("counts") or {}).get("tools", 0)
                      - (before.get("counts") or {}).get("tools", 0),
        "tokenDelta": after.get("tokenEstimate", 0) - before.get("tokenEstimate", 0),
        "findingsAdded": _summarize_findings(added),
        "findingsResolved": _summarize_findings(resolved),
    }


def _signed(value: float) -> str:
    return f"{value:+g}"


def render_diff_text(diff: dict) -> str:
    lines = [
        f"MCP Score diff — {diff['before']['server']} → {diff['after']['server']}",
        f"SCORE  {diff['before']['score']}/100 ({diff['before']['grade']}) → "
        f"{diff['after']['score']}/100 ({diff['after']['grade']})  "
        f"({_signed(diff['scoreDelta'])})",
        "",
    ]
    for cat in diff["categories"]:
        marker = " " if cat["delta"] == 0 else ("▲" if cat["delta"] > 0 else "▼")
        lines.append(f"{marker} {cat['name']:<18} {cat['before']:g} → {cat['after']:g}"
                     f"/{cat['possible']:g}  ({_signed(cat['delta'])})")
    lines.append("")
    lines.append(f"tools {_signed(diff['toolsDelta'])} · "
                 f"context cost {_signed(diff['tokenDelta'])} tokens")
    for title, key in (("New findings", "findingsAdded"),
                       ("Resolved findings", "findingsResolved")):
        items = diff[key]
        if items:
            lines += ["", f"{title} ({len(items)}):"]
            for f in items:
                where = f" [{f['tool']}]" if f["tool"] else ""
                lines.append(f"  {f['severity']}{where}: {f['message']}")
    if not diff["findingsAdded"] and not diff["findingsResolved"]:
        lines += ["", "No finding changes."]
    return "\n".join(lines)


def render_diff_markdown(diff: dict) -> str:
    arrow = "▲" if diff["scoreDelta"] > 0 else ("▼" if diff["scoreDelta"] < 0 else "■")
    lines = [
        "<!-- mcp-score -->",
        f"## MCP Score: {diff['before']['score']}/100 → {diff['after']['score']}/100 "
        f"({arrow} {_signed(diff['scoreDelta'])}, grade {diff['after']['grade']})",
        "",
        "| Category | Before | After | Δ |",
        "|---|---:|---:|---:|",
    ]
    for cat in diff["categories"]:
        lines.append(f"| {cat['name']} | {cat['before']:g} | {cat['after']:g} "
                     f"| {_signed(cat['delta'])} |")
    lines += ["", f"Tools {_signed(diff['toolsDelta'])} · context cost "
                  f"{_signed(diff['tokenDelta'])} tokens"]
    for title, key in (("New findings", "findingsAdded"),
                       ("Resolved findings", "findingsResolved")):
        items = diff[key]
        if items:
            lines += ["", f"### {title} ({len(items)})"]
            for f in items:
                where = f" `{f['tool']}`" if f["tool"] else ""
                lines.append(f"- **{f['severity']}**{where}: {f['message']}")
    return "\n".join(lines) + "\n"


def render_side_by_side(a: dict, b: dict, label_a: str = "A", label_b: str = "B") -> str:
    """Side-by-side table of two report dicts (live compare, v0.8.0)."""
    def name(report: dict, fallback: str) -> str:
        server = report.get("server") or {}
        return (server.get("name") or fallback).strip()

    name_a, name_b = name(a, label_a), name(b, label_b)
    cats_a = {c["name"]: c for c in a.get("categories", [])}
    cats_b = {c["name"]: c for c in b.get("categories", [])}
    order = list(cats_a) + [n for n in cats_b if n not in cats_a]

    def cell(cat: dict | None) -> str:
        return f"{cat['earned']:g}/{cat['possible']:g}" if cat else "—"

    def findings(report: dict, severity: str) -> int:
        return sum(1 for f in report.get("findings", [])
                   if f.get("severity") == severity)

    lines = [
        f"MCP Score compare — {name_a} vs {name_b}",
        "",
        f"{'':<20} {name_a:<24} {name_b:<24}",
        f"{'Score':<20} {a['score']}/100 ({a.get('grade', '')})"
        f"{'':<13} {b['score']}/100 ({b.get('grade', '')})",
    ]
    for cat_name in order:
        lines.append(f"{cat_name:<20} {cell(cats_a.get(cat_name)):<24} "
                     f"{cell(cats_b.get(cat_name)):<24}")
    lines += [
        f"{'Tools':<20} {(a.get('counts') or {}).get('tools', 0):<24} "
        f"{(b.get('counts') or {}).get('tools', 0):<24}",
        f"{'Context tokens':<20} ~{a.get('tokenEstimate', 0):<23} "
        f"~{b.get('tokenEstimate', 0):<23}",
        f"{'Errors':<20} {findings(a, 'error'):<24} {findings(b, 'error'):<24}",
        f"{'Warnings':<20} {findings(a, 'warning'):<24} {findings(b, 'warning'):<24}",
        "",
    ]
    if a["score"] == b["score"]:
        lines.append(f"Tied at {a['score']}/100.")
    else:
        winner, loser = (name_a, name_b) if a["score"] > b["score"] else (name_b, name_a)
        lines.append(f"{winner} leads {loser} by {abs(a['score'] - b['score'])} points.")
    return "\n".join(lines)


def render_side_by_side_markdown(a: dict, b: dict,
                                 label_a: str = "A", label_b: str = "B") -> str:
    """Markdown side-by-side (PR comments / docs)."""
    def name(report: dict, fallback: str) -> str:
        server = report.get("server") or {}
        return (server.get("name") or fallback).strip()

    name_a, name_b = name(a, label_a), name(b, label_b)
    cats_a = {c["name"]: c for c in a.get("categories", [])}
    cats_b = {c["name"]: c for c in b.get("categories", [])}
    order = list(cats_a) + [n for n in cats_b if n not in cats_a]

    def cell(cat: dict | None) -> str:
        return f"{cat['earned']:g}/{cat['possible']:g}" if cat else "—"

    lines = [
        f"## MCP Score compare: {name_a} vs {name_b}",
        "",
        f"| | {name_a} | {name_b} |",
        "|---|---:|---:|",
        f"| **Score** | **{a['score']}/100 ({a.get('grade', '')})** | "
        f"**{b['score']}/100 ({b.get('grade', '')})** |",
    ]
    for cat_name in order:
        lines.append(f"| {cat_name} | {cell(cats_a.get(cat_name))} | "
                     f"{cell(cats_b.get(cat_name))} |")
    lines += [
        f"| Tools | {(a.get('counts') or {}).get('tools', 0)} | "
        f"{(b.get('counts') or {}).get('tools', 0)} |",
        f"| Context tokens | ~{a.get('tokenEstimate', 0)} | "
        f"~{b.get('tokenEstimate', 0)} |",
        "",
    ]
    return "\n".join(lines)
