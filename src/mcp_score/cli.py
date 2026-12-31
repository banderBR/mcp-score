"""Command-line interface: check / plan / badge / diff / compare / history / init / serve / schema / leaderboard."""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shlex
import sys

from . import __version__
from .badge import BADGE_STYLES, badge_endpoint_json, badge_svg
from .compare import (compare_reports, load_report, render_diff_markdown,
                      render_diff_text, render_side_by_side,
                      render_side_by_side_markdown)
from .gates import PRESETS, evaluate_gates, resolve_gates
from .report_schema import REPORT_SCHEMA
from .history import append_history, load_history, render_history, trend_line
from .checker import Report, check_server
from .config import apply_ignore, load_config
from .client import MCPClientError, fetch_server_info
from .html_report import render_html
from .leaderboard import (load_entries, render_leaderboard,
                          render_leaderboard_html, rows_from_reports, score_entries)
from .outputs import render_junit, render_sarif
from .plan import build_plan, render_plan_markdown, render_plan_text
from .scaffold import init_repo
from .watch import watch as watch_files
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
    if getattr(report, "endpoint_url", ""):
        lines.append(f"endpoint: {report.endpoint_url}")
    lines.append(f"estimated context cost of tool list: ~{report.token_estimate} tokens")
    stats = report.annotation_stats
    if stats:
        lines.append(
            f"annotations: {stats['annotated']}/{stats['tools']} tools annotated "
            f"({stats['coveragePct']}%) · readOnly {stats['readOnly']} · "
            f"destructive {stats['destructive']} · openWorld {stats['openWorld']}")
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


PR_COMMENT_MARKER = "<!-- mcp-score -->"


def render_markdown(report: Report) -> str:
    lines = [PR_COMMENT_MARKER,
             f"## MCP Score: {report.score}/100 (grade {report.grade})", ""]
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
    parser.add_argument("--url", help="site link or direct MCP endpoint — discovery finds it either way, e.g. https://example.com or https://example.com/mcp")
    parser.add_argument("--header", action="append", default=[],
                        help="extra HTTP header 'Name: value' (repeatable)")
    parser.add_argument("--timeout", type=float, default=30.0, help="seconds per request (default 30)")
    parser.add_argument("--env", action="append", default=[], metavar="KEY=VALUE",
                        help="environment variable for the stdio server (repeatable)")
    parser.add_argument("--bearer-env", metavar="VAR",
                        help="read a bearer token from environment variable VAR "
                             "and send it as 'Authorization: Bearer <token>' "
                             "(keeps secrets out of shell history)")


def _expand_env(value: str) -> str:
    """Expand $VAR / ${VAR} in a header value from the environment."""
    def repl(match: re.Match) -> str:
        var = match.group(1) or match.group(2)
        if var not in os.environ:
            raise MCPClientError(
                f"environment variable {var} referenced in --header is not set")
        return os.environ[var]
    return re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)",
                  repl, value)


def _fetch(args: argparse.Namespace):
    headers = {}
    for raw in args.header:
        if ":" not in raw:
            raise MCPClientError(f"invalid --header '{raw}', expected 'Name: value'")
        name, value = raw.split(":", 1)
        headers[name.strip()] = _expand_env(value.strip())
    bearer_env = getattr(args, "bearer_env", None)
    if bearer_env:
        token = os.environ.get(bearer_env)
        if not token:
            raise MCPClientError(
                f"environment variable {bearer_env} (--bearer-env) is not set or empty")
        headers.setdefault("Authorization", f"Bearer {token}")
    env = {}
    for raw in getattr(args, "env", []):
        if "=" not in raw:
            raise MCPClientError(f"invalid --env '{raw}', expected 'KEY=VALUE'")
        key, value = raw.split("=", 1)
        env[key] = value
    command = shlex.split(args.command) if args.command else None
    return fetch_server_info(command=command, url=args.url, timeout=args.timeout,
                             headers=headers, env=env or None,
                             on_discovery=lambda msg: print(msg, file=sys.stderr))


def _write_badge(score: int, grade: str, server_name: str, args) -> int:
    output = args.output or ("mcp-score-badge.json" if args.format == "endpoint"
                             else "mcp-score-badge.svg")
    content = (badge_endpoint_json(score, grade, label=args.label,
                                   style=getattr(args, "style", "flat"))
               if args.format == "endpoint"
               else badge_svg(score, grade, label=args.label,
                              style=getattr(args, "style", "flat")))
    with open(output, "w", encoding="utf-8") as fh:
        fh.write(content)
    print(f"{server_name}: {score}/100 (grade {grade}) → {output}")
    return 0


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
    check.add_argument("--history", metavar="PATH",
                       help="append this score to a history JSON file and show the trend")
    check.add_argument("--sarif", metavar="PATH",
                       help="write a SARIF report to PATH (GitHub code scanning)")
    check.add_argument("--junit", metavar="PATH",
                       help="write a JUnit XML report to PATH (CI test reporters)")
    check.add_argument("--watch", action="store_true",
                       help="re-score whenever watched files change (Ctrl-C to stop)")
    check.add_argument("--watch-path", action="append", default=[], metavar="PATH",
                       help="file/dir to watch with --watch (repeatable; default: current dir)")
    check.add_argument("--watch-interval", type=float, default=1.0,
                       help="seconds between watch polls (default 1)")
    check.add_argument("--min-score", type=int, default=None,
                       help="exit with code 2 if the score is below this threshold (CI gate)")
    check.add_argument("--preset", choices=sorted(PRESETS), default=None,
                       help="gate preset: strict (90 + category floors), "
                            "balanced (80 + security>=80%%), lenient (60)")
    check.add_argument("--fail-on", action="append", default=[], metavar="CATEGORY=PCT",
                       help="per-category percent floor, e.g. --fail-on security=85 "
                            "(repeatable; categories: documentation, schema, "
                            "security, spec)")

    plan = sub.add_parser("plan", help="prioritized Now/Next/Later action plan "
                                       "with effort estimates, projected scores, "
                                       "and drafted example fixes")
    _add_target_args(plan)
    plan.add_argument("--json", action="store_true", help="output JSON instead of text")
    plan.add_argument("--markdown", action="store_true",
                      help="output Markdown checklist (for issues/PRs)")
    plan.add_argument("--from-report", metavar="PATH",
                      help="build the plan from a saved 'check --json' report "
                           "instead of auditing again")
    plan.add_argument("--config", metavar="PATH",
                      help="config file (default: ./mcp-score.toml if present); "
                           "ignore rules apply to the live audit")

    badge = sub.add_parser("badge", help="audit a server and write an SVG badge")
    _add_target_args(badge)
    badge.add_argument("--output", default=None,
                       help="badge file to write (default mcp-score-badge.svg, "
                            "or mcp-score-badge.json with --format endpoint)")
    badge.add_argument("--format", choices=["svg", "endpoint"], default="svg",
                       help="svg: offline badge file; endpoint: shields.io "
                            "endpoint JSON for a live-updating badge")
    badge.add_argument("--from-report", metavar="PATH",
                       help="build the badge from a saved 'check --json' report "
                            "instead of auditing again")
    badge.add_argument("--label", default="MCP Score", help="badge label")
    badge.add_argument("--style", choices=list(BADGE_STYLES), default="flat",
                       help="badge style (shields.io styles)")
    badge.add_argument("--config", metavar="PATH",
                       help="config file (default: ./mcp-score.toml if present)")

    init = sub.add_parser("init", help="scaffold mcp-score.toml + GitHub workflow "
                                       "in a repo and print the badge snippet")
    init.add_argument("--dir", default=".", help="repo directory (default: current)")
    init.add_argument("--command", default="python -m my_server",
                      help="how CI should start your server")
    init.add_argument("--min-score", type=int, default=80,
                      help="CI gate written into config/workflow (default 80)")
    init.add_argument("--force", action="store_true",
                      help="overwrite existing scaffold files")

    sub.add_parser("serve", help="run MCP Score itself as an MCP server over stdio "
                                  "(tools: score_server, score_tools, compare_scores, "
                                  "compare_servers, leaderboard_lookup)")

    diff = sub.add_parser("diff", help="compare two scores: saved reports, or a "
                                       "baseline report vs a live audit (CI regression gate)")
    diff.add_argument("before", help="baseline 'check --json' report file")
    diff.add_argument("after", nargs="?", help="new 'check --json' report file "
                                               "(omit with --command/--url to audit live)")
    _add_target_args(diff)
    diff.add_argument("--json", action="store_true", help="output JSON instead of text")
    diff.add_argument("--markdown", action="store_true", help="output Markdown (for PR comments)")
    diff.add_argument("--config", metavar="PATH",
                      help="config file for the live audit (ignore rules)")
    diff.add_argument("--max-drop", type=int, default=None, metavar="POINTS",
                      help="exit with code 2 if the score dropped by more than POINTS")

    history = sub.add_parser("history", help="show the score trend recorded by "
                                             "'check --history'")
    history.add_argument("path", help="history JSON file")
    history.add_argument("--json", action="store_true", help="output raw entries as JSON")

    compare = sub.add_parser("compare", help="audit two servers live and print "
                                              "a side-by-side report")
    for side in ("a", "b"):
        compare.add_argument(f"--command-{side}", help=f"stdio command for server {side.upper()}")
        compare.add_argument(f"--url-{side}", help=f"site link or direct MCP endpoint for server {side.upper()} (discovery finds it either way)")
        compare.add_argument(f"--header-{side}", action="append", default=[],
                             help=f"extra HTTP header for server {side.upper()} (repeatable)")
        compare.add_argument(f"--bearer-env-{side}", metavar="VAR",
                             help=f"bearer token env var for server {side.upper()}")
        compare.add_argument(f"--label-{side}", default=side.upper(),
                             help=f"display label for server {side.upper()}")
    compare.add_argument("--timeout", type=float, default=30.0,
                         help="seconds per request (default 30)")
    compare.add_argument("--json", action="store_true", help="output JSON instead of text")
    compare.add_argument("--markdown", action="store_true",
                         help="output Markdown table (for PR comments/docs)")

    sub.add_parser("schema", help="print the JSON Schema for 'check --json' reports")

    board = sub.add_parser("leaderboard", help="score many servers and render a ranked Markdown table")
    board.add_argument("--entries", help="JSON file: list of {name, command|url, homepage?}")
    board.add_argument("--reports-dir", help="directory of saved 'check --json' reports instead of live audits")
    board.add_argument("--output", help="write Markdown here instead of stdout")
    board.add_argument("--html", metavar="PATH",
                       help="also write a standalone HTML leaderboard page to PATH")
    board.add_argument("--title", default="MCP Score leaderboard", help="table title")
    board.add_argument("--timeout", type=float, default=30.0, help="seconds per request (default 30)")
    board.add_argument("--jobs", type=int, default=4,
                       help="parallel audits (default 4; 1 = sequential)")
    board.add_argument("--cache-dir", metavar="PATH",
                       help="cache successful audit reports here and reuse them")
    board.add_argument("--cache-ttl-hours", type=float, default=24.0,
                       help="reuse cached reports younger than this (default 24)")
    board.add_argument("--refresh", action="store_true",
                       help="ignore cached reports and re-audit everything")

    args = parser.parse_args(argv)

    if args.subcommand == "serve":
        return serve_mcp()

    if args.subcommand == "schema":
        print(json.dumps(REPORT_SCHEMA, indent=2, ensure_ascii=False))
        return 0

    if args.subcommand == "compare":
        reports = {}
        for side in ("a", "b"):
            side_args = argparse.Namespace(
                command=getattr(args, f"command_{side}"),
                url=getattr(args, f"url_{side}"),
                header=getattr(args, f"header_{side}"),
                bearer_env=getattr(args, f"bearer_env_{side}"),
                env=[], timeout=args.timeout)
            if not side_args.command and not side_args.url:
                print(f"error: give --command-{side} or --url-{side} for server "
                      f"{side.upper()}", file=sys.stderr)
                return 1
            try:
                reports[side] = check_server(_fetch(side_args)).to_dict()
            except MCPClientError as exc:
                print(f"error: server {side.upper()}: {exc}", file=sys.stderr)
                return 1
        if args.json:
            print(json.dumps({"a": reports["a"], "b": reports["b"],
                              "delta": compare_reports(reports["a"], reports["b"])},
                             indent=2, ensure_ascii=False))
        elif args.markdown:
            print(render_side_by_side_markdown(reports["a"], reports["b"],
                                               args.label_a, args.label_b))
        else:
            print(render_side_by_side(reports["a"], reports["b"],
                                      args.label_a, args.label_b))
        return 0

    if args.subcommand == "init":
        result = init_repo(directory=args.dir, command=args.command,
                           min_score=args.min_score, force=args.force)
        for relpath in result["created"]:
            print(f"created {relpath}")
        for relpath in result["skipped"]:
            print(f"skipped {relpath} (exists; --force to overwrite)")
        print("\nAdd this to your README:\n")
        print(result["badge"])
        return 0

    if args.subcommand == "history":
        try:
            entries = load_history(args.path)
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(entries, indent=2, ensure_ascii=False))
        else:
            print(render_history(entries))
        return 0

    if args.subcommand == "diff":
        try:
            before = load_report(args.before)
            if args.after and (args.command or args.url):
                print("error: give either an AFTER report file or --command/--url, not both",
                      file=sys.stderr)
                return 1
            if args.after:
                after = load_report(args.after)
            elif args.command or args.url:
                config = load_config(args.config)
                report = check_server(_fetch(args))
                apply_ignore(report, config.get("ignore", []))
                after = report.to_dict()
            else:
                print("error: give an AFTER report file or --command/--url to audit live",
                      file=sys.stderr)
                return 1
        except (OSError, ValueError, MCPClientError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        result = compare_reports(before, after)
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        elif args.markdown:
            print(render_diff_markdown(result))
        else:
            print(render_diff_text(result))
        if args.max_drop is not None and result["scoreDelta"] < -args.max_drop:
            print(f"score dropped {-result['scoreDelta']} points "
                  f"(max-drop {args.max_drop})", file=sys.stderr)
            return 2
        return 0

    if args.subcommand == "leaderboard":
        if bool(args.entries) == bool(args.reports_dir):
            print("error: provide exactly one of --entries or --reports-dir", file=sys.stderr)
            return 1
        try:
            if args.entries:
                rows = score_entries(load_entries(args.entries), timeout=args.timeout,
                                     jobs=max(1, args.jobs),
                                     cache_dir=args.cache_dir,
                                     cache_ttl_hours=args.cache_ttl_hours,
                                     refresh=args.refresh)
            else:
                rows = rows_from_reports(args.reports_dir)
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        markdown = render_leaderboard(
            rows, title=args.title,
            generated=datetime.date.today().isoformat())
        if args.html:
            with open(args.html, "w", encoding="utf-8") as fh:
                fh.write(render_leaderboard_html(
                    rows, title=args.title,
                    generated=datetime.date.today().isoformat()))
            print(f"HTML leaderboard → {args.html}")
        if args.output:
            with open(args.output, "w", encoding="utf-8") as fh:
                fh.write(markdown)
            scored = sum(1 for r in rows if r.score is not None)
            print(f"{scored}/{len(rows)} servers scored → {args.output}")
        else:
            print(markdown)
        return 0
    if args.subcommand == "plan":
        if args.from_report and (args.command or args.url):
            print("error: give either --from-report or --command/--url, not both",
                  file=sys.stderr)
            return 1
        try:
            if args.from_report:
                plan_data = build_plan(load_report(args.from_report))
            elif args.command or args.url:
                config = load_config(args.config)
                report = check_server(_fetch(args))
                apply_ignore(report, config.get("ignore", []))
                plan_data = build_plan(report)
            else:
                print("error: give --command/--url to audit live, or "
                      "--from-report PATH for a saved report", file=sys.stderr)
                return 1
        except (OSError, ValueError, MCPClientError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(plan_data, indent=2, ensure_ascii=False))
        elif args.markdown:
            print(render_plan_markdown(plan_data), end="")
        else:
            print(render_plan_text(plan_data))
        return 0
    if args.subcommand == "badge" and args.from_report:
        try:
            saved = load_report(args.from_report)
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        return _write_badge(saved["score"], saved.get("grade", ""),
                            (saved.get("server") or {}).get("name", "server"), args)
    try:
        config = load_config(getattr(args, "config", None))
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if getattr(args, "watch", False):
        paths = args.watch_path or ["."]
        print(f"watching {', '.join(paths)} — re-scoring on change, Ctrl-C to stop",
              file=sys.stderr)
        def _rerun(changed_paths):
            if changed_paths:
                print(f"\nchanged: {', '.join(changed_paths[:5])}"
                      f"{'…' if len(changed_paths) > 5 else ''}", file=sys.stderr)
            _audit_once(args, config)
        watch_files(paths, _rerun, interval=args.watch_interval)
        return 0
    return _audit_once(args, config)


def _audit_once(args, config) -> int:
    try:
        info = _fetch(args)
    except MCPClientError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    report = check_server(info)
    apply_ignore(report, config.get("ignore", []))

    if args.subcommand == "badge":
        return _write_badge(report.score, report.grade, report.server_name, args)

    history_result = None
    if getattr(args, "history", None):
        try:
            history_result = append_history(args.history, report)
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    try:
        min_score, fail_floors = resolve_gates(
            preset=getattr(args, "preset", None), min_score=args.min_score,
            fail_on_items=getattr(args, "fail_on", []), config=config)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if getattr(args, "sarif", None):
        with open(args.sarif, "w", encoding="utf-8") as fh:
            fh.write(render_sarif(report))
        print(f"SARIF report → {args.sarif}", file=sys.stderr if args.json else sys.stdout)
    if getattr(args, "junit", None):
        with open(args.junit, "w", encoding="utf-8") as fh:
            fh.write(render_junit(report, min_score=min_score))
        print(f"JUnit report → {args.junit}", file=sys.stderr if args.json else sys.stdout)
    if args.html:
        page = render_html(report, generated=datetime.date.today().isoformat())
        with open(args.html, "w", encoding="utf-8") as fh:
            fh.write(page)
        print(f"{report.server_name}: {report.score}/100 (grade {report.grade}) → {args.html}")
    elif args.json:
        payload = report.to_dict()
        if history_result is not None:
            payload["history"] = {
                "previousScore": (history_result["previous"] or {}).get("score"),
                "delta": history_result["delta"],
                "runs": history_result["runs"],
            }
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    elif args.markdown:
        print(render_markdown(report))
    else:
        print(render_text(report, verbose=args.verbose))
        if args.fix:
            print(render_fixes(report))
    if history_result is not None and not args.json:
        print(trend_line(history_result))
    failures = evaluate_gates(report, min_score, fail_floors)
    if failures:
        for failure in failures:
            print(f"gate failed: {failure}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
