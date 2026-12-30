"""Command-line interface: mcp-score check / badge."""

from __future__ import annotations

import argparse
import json
import shlex
import sys

from . import __version__
from .badge import badge_svg
from .checker import Report, check_server
from .client import MCPClientError, fetch_server_info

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
    check.add_argument("--verbose", action="store_true", help="show info-level findings too")
    check.add_argument("--min-score", type=int, default=None,
                       help="exit with code 2 if the score is below this threshold (CI gate)")

    badge = sub.add_parser("badge", help="audit a server and write an SVG badge")
    _add_target_args(badge)
    badge.add_argument("--output", default="mcp-score-badge.svg", help="badge file to write")
    badge.add_argument("--label", default="MCP Score", help="badge label")

    args = parser.parse_args(argv)
    try:
        info = _fetch(args)
    except MCPClientError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    report = check_server(info)

    if args.subcommand == "badge":
        svg = badge_svg(report.score, report.grade, label=args.label)
        with open(args.output, "w", encoding="utf-8") as fh:
            fh.write(svg)
        print(f"{report.server_name}: {report.score}/100 (grade {report.grade}) → {args.output}")
        return 0

    if args.json:
        print(json.dumps(report.to_dict(), indent=2, ensure_ascii=False))
    elif args.markdown:
        print(render_markdown(report))
    else:
        print(render_text(report, verbose=args.verbose))
    if args.min_score is not None and report.score < args.min_score:
        print(f"score {report.score} is below --min-score {args.min_score}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
