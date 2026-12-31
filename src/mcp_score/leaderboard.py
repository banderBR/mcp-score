"""Leaderboard: score many MCP servers and render a ranked Markdown table.

Two input modes:
  - an entries file: JSON list of {"name", "command"|"url", "homepage"?}
  - a directory of saved ``mcp-score check --json`` reports

Servers that fail to answer are listed separately with the error, never
silently dropped and never given an invented score.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import shlex
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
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
    errors: int = 0          # error-severity findings (v0.9.0)
    warnings: int = 0        # warning-severity findings
    annotation_pct: int | None = None
    top_fix: str = ""        # highest-value ranked fix, if any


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


def _row_from_report(row: Row, report) -> Row:
    row.score = report.score
    row.grade = report.grade
    row.tools = report.tool_count
    row.token_estimate = report.token_estimate
    row.categories = {c.name: (c.earned, c.possible) for c in report.categories}
    row.errors = sum(1 for f in report.findings if f.severity == "error")
    row.warnings = sum(1 for f in report.findings if f.severity == "warning")
    stats = report.annotation_stats or {}
    row.annotation_pct = stats.get("coveragePct")
    fixes = [g for g in report.suggestions() if g["points"] > 0]
    if fixes:
        row.top_fix = f"+~{fixes[0]['points']:g} pts: {fixes[0]['fix']}"
    return row


def _cache_path(cache_dir: str, entry: dict) -> str:
    # Hash the target (command/url + env *keys* only, never values) so a
    # placeholder or real credential never lands in a filename or file.
    key = json.dumps({
        "command": entry.get("command", ""), "url": entry.get("url", ""),
        "env_keys": sorted((entry.get("env") or {}).keys()),
    }, sort_keys=True)
    digest = hashlib.sha256(key.encode()).hexdigest()[:24]
    return os.path.join(cache_dir, f"{digest}.json")


def _load_cached(cache_dir: str, entry: dict, ttl_hours: float) -> dict | None:
    try:
        with open(_cache_path(cache_dir, entry), encoding="utf-8") as fh:
            payload = json.load(fh)
    except (OSError, ValueError):
        return None
    if ttl_hours > 0 and time.time() - payload.get("cached_at", 0) > ttl_hours * 3600:
        return None
    return payload.get("report")


def _store_cached(cache_dir: str, entry: dict, report_dict: dict) -> None:
    try:
        os.makedirs(cache_dir, exist_ok=True)
        with open(_cache_path(cache_dir, entry), "w", encoding="utf-8") as fh:
            json.dump({"cached_at": time.time(), "report": report_dict}, fh)
    except OSError:
        pass  # cache is an optimization; never fail an audit over it


def _row_from_dict(row: Row, data: dict) -> Row:
    row.score = int(data["score"])
    row.grade = str(data.get("grade", ""))
    row.tools = int((data.get("counts") or {}).get("tools", 0))
    row.token_estimate = int(data.get("tokenEstimate", 0))
    row.categories = {c["name"]: (c["earned"], c["possible"])
                      for c in data.get("categories", [])}
    findings = data.get("findings", [])
    row.errors = sum(1 for f in findings if f.get("severity") == "error")
    row.warnings = sum(1 for f in findings if f.get("severity") == "warning")
    row.annotation_pct = (data.get("annotations") or {}).get("coveragePct")
    fixes = [g for g in data.get("suggestions", []) if g.get("points", 0) > 0]
    if fixes:
        row.top_fix = f"+~{fixes[0]['points']:g} pts: {fixes[0]['fix']}"
    return row


def score_entries(entries: list[dict], timeout: float = 30.0, fetch=fetch_server_info,
                  jobs: int = 1, cache_dir: str | None = None,
                  cache_ttl_hours: float = 24.0, refresh: bool = False) -> list[Row]:
    """Audit every entry; failures become rows with an error, not exceptions.

    ``jobs`` > 1 audits in parallel threads (audits are subprocess/network
    bound, so threads are enough); row order always matches entry order.
    With ``cache_dir``, successful reports are cached as JSON and reused
    within ``cache_ttl_hours`` unless ``refresh`` is set.
    """
    def audit(entry: dict) -> Row:
        row = Row(name=str(entry["name"]), homepage=str(entry.get("homepage", "") or ""),
                  note=str(entry.get("note", "") or ""))
        if cache_dir and not refresh:
            cached = _load_cached(cache_dir, entry, cache_ttl_hours)
            if cached is not None:
                return _row_from_dict(row, cached)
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
            return row
        except Exception as exc:  # one bad server must not kill the board
            row.error = f"{type(exc).__name__}: {exc}"
            return row
        if cache_dir:
            _store_cached(cache_dir, entry, report.to_dict())
        return _row_from_report(row, report)

    if jobs and jobs > 1 and len(entries) > 1:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            return list(pool.map(audit, entries))
    return [audit(entry) for entry in entries]


def leaderboard_stats(rows: list[Row]) -> dict:
    """Summary statistics over scored rows (median/mean/distribution)."""
    scored = [r for r in rows if r.score is not None]
    scores = sorted(r.score for r in scored if r.score is not None)
    distribution = {g: sum(1 for r in scored if r.grade == g)
                    for g in ("A", "B", "C", "D", "F")}
    return {
        "audited": len(rows),
        "scored": len(scored),
        "failed": len(rows) - len(scored),
        "median": statistics.median(scores) if scores else None,
        "mean": round(statistics.fmean(scores), 1) if scores else None,
        "distribution": distribution,
        "total_tools": sum(r.tools for r in scored),
        "total_tokens": sum(r.token_estimate for r in scored),
    }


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
        row = Row(name=str(server.get("name") or filename[:-5]))
        rows.append(_row_from_dict(row, data))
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
    stats = leaderboard_stats(rows)
    if stats["scored"]:
        dist = " · ".join(f"{g}×{n}" for g, n in stats["distribution"].items() if n)
        lines += [
            f"**{stats['audited']} servers audited live · {stats['scored']} scored · "
            f"{stats['failed']} could not be audited** (listed below with the real "
            f"error). Median **{stats['median']:g}**, mean **{stats['mean']:g}**. "
            f"Grades: {dist}. {stats['total_tools']} tools, "
            f"~{stats['total_tokens']} tokens of context across all scored servers.",
            "",
        ]
    lines.append("| # | Server | Score | Grade | Docs | Schema | Security | Spec | Tools | Context cost |")
    lines.append("|---:|---|---:|:---:|---:|---:|---:|---:|---:|---:|")
    for rank, row in enumerate(scored, 1):
        name = f"[{row.name}]({row.homepage})" if row.homepage else row.name
        lines.append(
            f"| {rank} | {name} | {row.score}/100 | {row.grade} "
            f"| {_cell(row, 'Documentation')} | {_cell(row, 'Schema quality')} "
            f"| {_cell(row, 'Security')} | {_cell(row, 'Spec compliance')} "
            f"| {row.tools} | ~{row.token_estimate} tokens |")
    fixable = [r for r in scored if r.top_fix]
    if fixable:
        lines += ["", "## Biggest single win per server (lowest scores first)", "",
                  "The highest-value fix MCP Score found for each server — "
                  "most are an afternoon of work, not a rewrite.", ""]
        for row in sorted(fixable, key=lambda r: (r.score or 0))[:15]:
            lines.append(f"- **{row.name}** ({row.score}/100) — {row.top_fix}")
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


_GRADE_COLORS = {"A": "#1a7f37", "B": "#2da44e", "C": "#bf8700",
                 "D": "#d4760a", "F": "#cf222e"}


def render_leaderboard_html(rows: list[Row], title: str = "MCP Score leaderboard",
                            generated: str = "") -> str:
    """Standalone shareable HTML leaderboard: inline CSS, no scripts/assets."""
    scored = sorted((r for r in rows if r.score is not None),
                    key=lambda r: (-(r.score or 0), r.name.lower()))
    failed = [r for r in rows if r.score is None]
    esc = html.escape
    body_rows = []
    for rank, row in enumerate(scored, 1):
        name = (f'<a href="{esc(row.homepage, quote=True)}">{esc(row.name)}</a>'
                if row.homepage else esc(row.name))
        color = _GRADE_COLORS.get(row.grade, "#57606a")
        cells = "".join(f"<td>{esc(_cell(row, c))}</td>" for c in
                        ("Documentation", "Schema quality", "Security",
                         "Spec compliance"))
        body_rows.append(
            f"<tr><td>{rank}</td><td class='name'>{name}</td>"
            f"<td><span class='score' style='background:{color}'>"
            f"{row.score}/100 {esc(row.grade)}</span></td>{cells}"
            f"<td>{row.tools}</td><td>~{row.token_estimate} tokens</td>"
            f"<td>{row.errors}✗ {row.warnings}⚠</td>"
            f"<td class='fix'>{esc(row.top_fix)}</td></tr>")
    notes = [r for r in rows if r.note]
    notes_html = ""
    if notes:
        items = "".join(f"<li><strong>{esc(r.name)}</strong> — {esc(r.note)}</li>"
                        for r in notes)
        notes_html = f"<h2>Notes</h2><ul>{items}</ul>"
    failed_html = ""
    if failed:
        items = "".join(f"<li><strong>{esc(r.name)}</strong> — {esc(r.error)}</li>"
                        for r in failed)
        failed_html = f"<h2>Could not be audited</h2><ul>{items}</ul>"
    stats = leaderboard_stats(rows)
    stats_html = ""
    if stats["scored"]:
        dist = " · ".join(f"{g}×{n}" for g, n in stats["distribution"].items() if n)
        cards = [("Audited", stats["audited"]), ("Scored", stats["scored"]),
                 ("Median", f"{stats['median']:g}"), ("Mean", f"{stats['mean']:g}"),
                 ("Grades", dist), ("Tools", stats["total_tools"])]
        stats_html = "<div class='cards'>" + "".join(
            f"<div class='card'><div class='card-num'>{esc(str(v))}</div>"
            f"<div class='card-label'>{esc(k)}</div></div>" for k, v in cards) + "</div>"
    generated_html = f"<p class='meta'>Generated {esc(generated)} with " \
        "<a href='https://github.com/banderBR/mcp-score'>MCP Score</a>. " \
        "Scores grade documentation, schema quality, security annotations, " \
        "and spec compliance — not a runtime safety guarantee.</p>" if generated else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>
body{{font-family:system-ui,sans-serif;margin:2rem auto;max-width:80rem;padding:0 1rem;color:#1f2328}}
.wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%}}th,td{{padding:.45rem .6rem;border-bottom:1px solid #d8dee4;text-align:left}}
th{{background:#f6f8fa}}.name{{font-weight:600}}.score{{color:#fff;border-radius:.5rem;padding:.15rem .5rem;font-weight:700;white-space:nowrap}}
.meta{{color:#57606a}}.cards{{display:flex;flex-wrap:wrap;gap:.75rem;margin:1rem 0}}
.card{{border:1px solid #d8dee4;border-radius:.75rem;padding:.7rem 1rem;min-width:7rem}}
.card-num{{font-size:1.4rem;font-weight:800}}.card-label{{color:#57606a;font-size:.8rem}}
.fix{{color:#57606a;font-size:.85rem;max-width:22rem}}
@media (prefers-color-scheme:dark){{.card{{border-color:#30363d}}.card-label,.fix{{color:#8b949e}}}}a{{color:#0969da;text-decoration:none}}a:hover{{text-decoration:underline}}
@media (prefers-color-scheme:dark){{body{{background:#0d1117;color:#e6edf3}}th{{background:#161b22}}th,td{{border-color:#30363d}}.meta{{color:#8b949e}}}}
</style></head><body>
<h1>{esc(title)}</h1>
{generated_html}
{stats_html}
<div class='wrap'><table><thead><tr><th>#</th><th>Server</th><th>Score</th><th>Docs</th><th>Schema</th>
<th>Security</th><th>Spec</th><th>Tools</th><th>Context cost</th><th>Findings</th><th>Top fix</th></tr></thead>
<tbody>{''.join(body_rows)}</tbody></table></div>
{notes_html}{failed_html}
<p>Think a score is unfair? Run <code>mcp-score check</code> yourself, fix what it
flags, and ask for a re-score — that is the point of the tool.</p>
</body></html>
"""
