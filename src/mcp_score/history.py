"""Score history: append each audit to a JSON file and show the trend.

``mcp-score check --history scores.json`` appends one entry per run;
``mcp-score history scores.json`` prints the recorded trend. Commit the
file and your README badge, leaderboard, and release notes can all point
at real, dated measurements instead of vibes.

File format: a JSON list of entries (a ``{"history": [...]}`` object is
also accepted when reading). Zero dependencies.
"""

from __future__ import annotations

import datetime
import json
import os

SPARK = "▁▂▃▄▅▆▇█"


def load_history(path: str) -> list[dict]:
    """Read history entries; [] when the file does not exist yet."""
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict):
        data = data.get("history")
    if not isinstance(data, list) or not all(isinstance(e, dict) for e in data):
        raise ValueError(f"{path} is not an MCP Score history file "
                         "(expected a JSON list of entries)")
    return data


def entry_from_report(report, when: str | None = None) -> dict:
    """Build one history entry from a checker Report."""
    return {
        "date": when or datetime.date.today().isoformat(),
        "server": report.server_name,
        "version": report.server_version,
        "score": report.score,
        "grade": report.grade,
        "tools": report.tool_count,
        "tokenEstimate": report.token_estimate,
        "categories": {c.name: c.earned for c in report.categories},
    }


def append_history(path: str, report, when: str | None = None) -> dict:
    """Append this audit to the history file.

    Returns {"entry", "previous", "delta", "runs"} where previous/delta are
    None on the first recorded run for this server.
    """
    entries = load_history(path)
    entry = entry_from_report(report, when=when)
    previous = next((e for e in reversed(entries)
                     if e.get("server") == entry["server"]), None)
    entries.append(entry)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(entries, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    return {
        "entry": entry,
        "previous": previous,
        "delta": (entry["score"] - previous["score"]) if previous else None,
        "runs": sum(1 for e in entries if e.get("server") == entry["server"]),
    }


def trend_line(result: dict) -> str:
    """One-line summary of an append_history result, for CLI output."""
    entry = result["entry"]
    if result["previous"] is None:
        return (f"history: first recorded run for {entry['server']} "
                f"({entry['score']}/100)")
    delta = result["delta"]
    arrow = "▲" if delta > 0 else ("▼" if delta < 0 else "■")
    return (f"history: {entry['server']} {result['previous']['score']} → "
            f"{entry['score']}/100 ({arrow} {delta:+d} since "
            f"{result['previous'].get('date', '?')}, run #{result['runs']})")


def sparkline(scores: list[int]) -> str:
    """Tiny unicode trend of scores (0-100) for terminal display."""
    if not scores:
        return ""
    return "".join(SPARK[min(len(SPARK) - 1, max(0, int(s * len(SPARK) / 101)))]
                   for s in scores)


def render_history(entries: list[dict]) -> str:
    """Human-readable trend table, grouped by server in first-seen order."""
    if not entries:
        return "No history recorded yet. Run: mcp-score check --history <file> ..."
    servers: list[str] = []
    for entry in entries:
        name = str(entry.get("server", "?"))
        if name not in servers:
            servers.append(name)
    lines = []
    for name in servers:
        runs = [e for e in entries if str(e.get("server", "?")) == name]
        scores = [int(e.get("score", 0)) for e in runs]
        lines.append(f"{name}  {sparkline(scores)}  "
                     f"{scores[0]} → {scores[-1]}/100 over {len(runs)} run(s)")
        for entry in runs:
            lines.append(f"  {entry.get('date', '?')}  {entry.get('score', '?'):>3}/100 "
                         f"({entry.get('grade', '?')})  v{entry.get('version') or '?'} · "
                         f"{entry.get('tools', '?')} tools · "
                         f"~{entry.get('tokenEstimate', '?')} tokens")
    return "\n".join(lines)
