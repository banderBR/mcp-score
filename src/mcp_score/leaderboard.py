"""Leaderboard: score many MCP servers and render a ranked Markdown table.

Two input modes:
  - an entries file: JSON list of {"name", "command"|"url", "homepage"?}
  - a directory of saved ``mcp-score check --json`` reports

Servers that fail to answer are listed separately with the error, never
silently dropped and never given an invented score.
"""

from __future__ import annotations

import json
import os
import shlex
from dataclasses import dataclass, field

from .checker import check_server
from .client import MCPClientError, fetch_server_info


@dataclass
class Row:
    name: str
    score: int | None = None
    grade: str = ""
    tools: int = 0
    token_estimate: int = 0
    categories: dict = field(default_factory=dict)  # name -> (earned, possible)
    homepage: str = ""
    error: str = ""
    note: str = ""


def load_entries(path: str) -> list[dict]:
    """Load and validate a leaderboard entries file."""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        data = data.get("servers")
    if not isinstance(data, list) or not data:
        raise ValueError("entries file must be a non-empty JSON list of servers")
    entries = []
    for i, entry in enumerate(data):
        if not isinstance(entry, dict) or not entry.get("name"):
            raise ValueError(f"entry {i} is missing a 'name'")
        if bool(entry.get("command")) == bool(entry.get("url")):
            raise ValueError(
                f"entry '{entry['name']}' must have exactly one of 'command' or 'url'")
        if "env" in entry and not isinstance(entry["env"], dict):
            raise ValueError(f"entry '{entry['name']}' env must be an object")
        entries.append(entry)
    return entries


def score_entries(entries: list[dict], timeout: float = 30.0, fetch=fetch_server_info) -> list[Row]:
    """Audit every entry; failures become rows with an error, not exceptions."""
    rows = []
    for entry in entries:
        row = Row(name=str(entry["name"]), homepage=str(entry.get("homepage", "") or ""),
                  note=str(entry.get("note", "") or ""))
        try:
            info = fetch(
                command=shlex.split(entry["command"]) if entry.get("command") else None,
                url=entry.get("url"),
                timeout=timeout,
                env={str(k): str(v) for k, v in (entry.get("env") or {}).items()} or None,
            )
            report = check_server(info)
        except MCPClientError as exc:
            row.error = str(exc)
        else:
            row.score = report.score
            row.grade = report.grade
            row.tools = report.tool_count
            row.token_estimate = report.token_estimate
            row.categories = {c.name: (c.earned, c.possible) for c in report.categories}
        rows.append(row)
    return rows


def rows_from_reports(directory: str) -> list[Row]:
    """Build rows from saved ``check --json`` report files in a directory."""
    rows = []
    for filename in sorted(os.listdir(directory)):
        if not filename.endswith(".json"):
            continue
        path = os.path.join(directory, filename)
        try:
            with open(path, encoding="utf-8") as fh:
                data = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict) or "score" not in data:
            continue
        server = data.get("server") or {}
        rows.append(Row(
            name=str(server.get("name") or filename[:-5]),
            score=int(data["score"]),
            grade=str(data.get("grade", "")),
            tools=int((data.get("counts") or {}).get("tools", 0)),
            token_estimate=int(data.get("tokenEstimate", 0)),
            categories={c["name"]: (c["earned"], c["possible"])
                        for c in data.get("categories", [])},
        ))
    if not rows:
        raise ValueError(f"no MCP Score JSON reports found in {directory}")
    return rows


def _cell(row: Row, category: str) -> str:
    earned_possible = row.categories.get(category)
    if not earned_possible:
        return "—"
    earned, possible = earned_possible
    return f"{earned:g}/{possible:g}"


def render_leaderboard(rows: list[Row], title: str = "MCP Score leaderboard",
                       generated: str = "") -> str:
    """Render ranked Markdown. Scored rows first (best first), failures last."""
    scored = sorted((r for r in rows if r.score is not None),
                    key=lambda r: (-(r.score or 0), r.name.lower()))
    failed = [r for r in rows if r.score is None]

    lines = [f"# {title}", ""]
    if generated:
        lines += [f"Generated {generated} with "
                  "[MCP Score](https://github.com/banderBR/mcp-score). "
                  "Scores grade documentation, schema quality, security annotations, "
                  "and spec compliance — they are not a runtime safety guarantee.", ""]
    lines.append("| # | Server | Score | Grade | Docs | Schema | Security | Spec | Tools | Context cost |")
    lines.append("|---:|---|---:|:---:|---:|---:|---:|---:|---:|---:|")
    for rank, row in enumerate(scored, 1):
        name = f"[{row.name}]({row.homepage})" if row.homepage else row.name
        lines.append(
            f"| {rank} | {name} | {row.score}/100 | {row.grade} "
            f"| {_cell(row, 'Documentation')} | {_cell(row, 'Schema quality')} "
            f"| {_cell(row, 'Security')} | {_cell(row, 'Spec compliance')} "
            f"| {row.tools} | ~{row.token_estimate} tokens |")
    notes = [r for r in rows if r.note]
    if notes:
        lines += ["", "## Notes", ""]
        for row in notes:
            lines.append(f"- **{row.name}** — {row.note}")
    if failed:
        lines += ["", "## Could not be audited", ""]
        for row in failed:
            lines.append(f"- **{row.name}** — {row.error}")
    lines += ["", "Think a score is unfair? Run `mcp-score check` yourself, fix what it "
                  "flags, and ask for a re-score — that is the point of the tool.", ""]
    return "\n".join(lines)
