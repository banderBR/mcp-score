"""Command-line interface: mcp-score check / badge / serve / leaderboard."""

from __future__ import annotations

import argparse
import datetime
import json
import shlex
import sys

from . import __version__
from .badge import badge_svg
from .checker import Report, check_server
from .config import apply_ignore, load_config
from .client import MCPClientError, fetch_server_info
from .html_report import render_html
from .leaderboard import load_entries, render_leaderboard, rows_from_reports, score_entries
from .server import serve as serve_mcp

SEVERITY_ICON = {"error": "✗", "warning": "⚠", "info": "·"}


def _bar(pct: float, width: int = 20) -> str:
    filled = round(width * pct / 100)
    return "█" * filled + "░" * (width - filled)


def render_text(report: Report, verbose: bool = False) -> str:
    lines = []
    lines.append(f"MCP Score — {report.server_name} {report.server_version}".rstrip())
    lines.append(
        f"transport: {report.transport} · protocol: {report.protocol_version or '?'} · "
        f"tools: {report.tool_count} · prompts: {report.prompt_count} · "
        f"resources: {report.resource_count}"
    )
    lines.append(f"estimated context cost of tool list: ~{report.token_estimate} tokens")
    lines.append("")
    for cat in report.categories:
        lines.append(f"{cat.name:<18} {_bar(cat.pct)} {cat.earned:g}/{cat.possible:g}")
    lines.append("")
    lines.append(f"SCORE  {report.score}/100  (grade {report.grade})")
    shown = [f for f in report.findings if verbose or f.severity != "info"]
    if shown:
        lines.append("")
        lines.append("Findings:")
        for f in shown:
            where = f" [{f.tool}]" if f.tool else ""
            lines.append(f"  {SEVERITY_ICON.get(f.severity, '?')} {f.severity}{where}: {f.message}")
        hidden = len(report.findings) - len(shown)
        if hidden:
            lines.append(f"  … {hidden} info finding(s) hidden; run with --verbose to see all.")
    return "\n".join(lines)


def render_fixes(report: Report) -> str:
    """Ranked fix list: what to change first to raise the score."""
    suggestions = [g for g in report.suggestions() if g["points"] > 0]
    if not suggestions:
        return "No scored fixes left — nothing is costing points."
    lines = ["", "How to raise the score (ranked by points):"]
    for i, g in enumerate(suggestions, 1):
        tools = f" [{', '.join(g['tools'][:4])}{'…' if len(g['tools']) > 4 else ''}]" if g["tools"] else ""
        lines.append(f"  {i}. (+~{g['points']:g} pts, {g['count']} finding(s)){tools} {g['fix']}")
    return "\n".join(lines)


def render_markdown(report: Report) -> str:
    lines = [f"## MCP Score: {report.score}/100 (grade {report.grade})", ""]
    lines.append(f"**{report.server_name}** {report.server_version} · "
                 f"{report.tool_count} tools · ~{report.token_estimate} tokens of context")
    lines.append("")
    lines.append("| Category | Score |")
    lines.append("|---|---:|")
    for cat in report.categories:
        lines.append(f"| {cat.name} | {cat.earned:g}/{cat.possible:g} |")
    shown = [f for f in report.findings if f.severity != "info"]
    if shown:
        lines.append("")
        lines.append("### Findings")
        for f in shown:
            where = f" `{f.tool}`" if f.tool else ""
            lines.append(f"- **{f.severity}**{where}: {f.message}")
    suggestions = [g for g in report.suggestions() if g["points"] > 0]
    if suggestions:
        lines.append("")
        lines.append("### How to raise the score")
        for g in suggestions:
            lines.append(f"- (+~{g['points']:g} pts) {g['fix']}")
    return "\n".join(lines) + "\n"


def _add_target_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--command", help='stdio server command, e.g. --command "npx -y @modelcontextprotocol/server-filesystem /tmp"')
    parser.add_argument("--url", help="Streamable HTTP endpoint, e.g. https://example.com/mcp")
    parser.add_argument("--header", action="append", default=[],
                        help="extra HTTP header 'Name: value' (repeatable)")
    parser.add_argument("--timeout", type=float, default=30.0, help="seconds per request (default 30)")


def _fetch(args: argparse.Namespace):
    headers = {}
    for raw in args.header:
        if ":" not in raw:
            raise MCPClientError(f"invalid --header '{raw}', expected 'Name: value'")
        name, value = raw.split(":", 1)
        headers[name.strip()] = value.strip()
    command = shlex.split(args.command) if args.command else None
    return fetch_server_info(command=command, url=args.url, timeout=args.timeout, headers=headers)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="mcp-score",
        description="Quality and security checker for Model Context Protocol (MCP) servers.")
    parser.add_argument("--version", action="version", version=f"mcp-score {__version__}")
    sub = parser.add_subparsers(dest="subcommand", required=True)

    check = sub.add_parser("check", help="audit an MCP server and print its score")
    _add_target_args(check)
    check.add_argument("--json", action="store_true", help="output JSON instead of text")
    check.add_argument("--markdown", action="store_true", help="output Markdown (for PR comments)")
    check.add_argument("--html", metavar="PATH",
                       help="write a standalone HTML report to PATH (shareable, no external assets)")
    check.add_argument("--verbose", action="store_true", help="show info-level findings too")
    check.add_argument("--fix", action="store_true",
                       help="append a ranked list of fixes, most points first")
    check.add_argument("--config", metavar="PATH",
                       help="config file (default: ./mcp-score.toml if present); "
                            "supports min-score and ignore = [rule codes]")
    check.add_argument("--min-score", type=int, default=None,
                       help="exit with code 2 if the score is below this threshold (CI gate)")

    badge = sub.add_parser("badge", help="audit a server and write an SVG badge")
    _add_target_args(badge)
    badge.add_argument("--output", default="mcp-score-badge.svg", help="badge file to write")
    badge.add_argument("--label", default="MCP Score", help="badge label")
    badge.add_argument("--config", metavar="PATH",
                       help="config file (default: ./mcp-score.toml if present)")

    sub.add_parser("serve", help="run MCP Score itself as an MCP server over stdio "
                                  "(tools: score_server, score_tools)")

    board = sub.add_parser("leaderboard", help="score many servers and render a ranked Markdown table")
    board.add_argument("--entries", help="JSON file: list of {name, command|url, homepage?}")
    board.add_argument("--reports-dir", help="directory of saved 'check --json' reports instead of live audits")
    board.add_argument("--output", help="write Markdown here instead of stdout")
    board.add_argument("--title", default="MCP Score leaderboard", help="table title")
    board.add_argument("--timeout", type=float, default=30.0, help="seconds per request (default 30)")

    args = parser.parse_args(argv)

    if args.subcommand == "serve":
        return serve_mcp()

    if args.subcommand == "leaderboard":
        if bool(args.entries) == bool(args.reports_dir):
            print("error: provide exactly one of --entries or --reports-dir", file=sys.stderr)
            return 1
        try:
            if args.entries:
                rows = score_entries(load_entries(args.entries), timeout=args.timeout)
            else:
                rows = rows_from_reports(args.reports_dir)
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        markdown = render_leaderboard(
            rows, title=args.title,
            generated=datetime.date.today().isoformat())
        if args.output:
            with open(args.output, "w", encoding="utf-8") as fh:
                fh.write(markdown)
            scored = sum(1 for r in rows if r.score is not None)
            print(f"{scored}/{len(rows)} servers scored → {args.output}")
        else:
            print(markdown)
        return 0
    try:
        config = load_config(getattr(args, "config", None))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    try:
        info = _fetch(args)
    except MCPClientError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    report = check_server(info)
    apply_ignore(report, config.get("ignore", []))

    if args.subcommand == "badge":
        svg = badge_svg(report.score, report.grade, label=args.label)
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(svg)
        print(f"{report.server_name}: {report.score}/100 (grade {report.grade}) → {args.output}")
        return 0

    if args.html:
        page = render_html(report, generated=datetime.date.today().isoformat())
        with open(args.html, "w", encoding="utf-8") as fh:
            fh.write(page)
        print(f"{report.server_name}: {report.score}/100 (grade {report.grade}) → {args.html}")
    elif args.json:
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    elif args.markdown:
        print(render_markdown(report))
    else:
        print(render_text(report, verbose=args.verbose))
        if args.fix:
            print(render_fixes(report))
    min_score = args.min_score if args.min_score is not None else config.get("min_score")
    if min_score is not None and report.score < min_score:
        print(f"score {report.score} is below min-score {min_score}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
