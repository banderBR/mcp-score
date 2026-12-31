"""MCP-server mode: expose MCP Score itself as an MCP server over stdio.

Run with ``mcp-score serve``. Any MCP client can then ask an agent to audit
another server, or audit a raw tool list inline, without leaving the chat.

Tools:
  - ``score_server``: audit a server by stdio command line or HTTP endpoint.
  - ``score_tools``: audit a tool list supplied directly as JSON.
  - ``compare_scores``: score two tool lists (before/after) and return deltas.
  - ``compare_servers``: audit two live servers and compare them side by side.
  - ``leaderboard_lookup``: look a server up in the bundled leaderboard snapshot.

Zero dependencies, standard library only. Note that ``score_server`` starts
the command it is given, exactly like the CLI does; only point it at servers
you trust enough to run.
"""

from __future__ import annotations

import json
import shlex
import sys
from typing import TextIO

from . import __version__
from .checker import KNOWN_PROTOCOL_VERSIONS, check_server
from .compare import compare_reports
from .client import PROTOCOL_VERSION, MCPClientError, ServerInfo, fetch_server_info
from .leaderboard_data import ENTRIES as LEADERBOARD_ENTRIES
from .leaderboard_data import GENERATED as LEADERBOARD_GENERATED
from .leaderboard_data import MEAN as LEADERBOARD_MEAN
from .leaderboard_data import MEDIAN as LEADERBOARD_MEDIAN

SERVER_INFO = {"name": "mcp-score", "version": __version__}
INSTRUCTIONS = (
    "Use score_server to audit an MCP server by its stdio command line or HTTP "
    "endpoint, or score_tools to audit a tool list you already have as JSON. "
    "Use compare_scores to see how a tool-list change moved the score, "
    "compare_servers to audit two live servers side by side, and "
    "leaderboard_lookup to see how a known server ranked in the bundled "
    "leaderboard snapshot. All audits return a score out of 100 across "
    "documentation, schema quality, security, and spec compliance, with "
    "findings you can act on. Auditing never invokes the audited server's tools."
)

TOOLS = [
    {
        "name": "score_server",
        "title": "Score an MCP server",
        "description": (
            "Audit an MCP server and return its quality and security score out of 100, "
            "with per-category points and findings. Provide exactly one of 'command' "
            "(a stdio server command line, started locally) or 'url' (a Streamable "
            "endpoint address). The audited server's tools are listed, never invoked."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Stdio server command line, e.g. 'npx -y @modelcontextprotocol/server-filesystem /tmp'.",
                    "maxLength": 2000,
                    "examples": ["npx -y @modelcontextprotocol/server-filesystem /tmp"],
                },
                "url": {
                    "type": "string",
                    "description": "Streamable endpoint address of the server to audit.",
                    "format": "uri",
                    "maxLength": 2000,
                    "examples": ["https://example.com/mcp"],
                },
                "timeout_seconds": {
                    "type": "number",
                    "description": "Seconds to wait for each protocol reply.",
                    "minimum": 1,
                    "maximum": 120,
                    "default": 30,
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "score": {"type": "integer", "description": "Overall score, 0-100."},
                "grade": {"type": "string", "description": "Letter grade A-F."},
            },
            "required": ["score", "grade"],
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False,
                        "idempotentHint": True, "openWorldHint": True},
    },
    {
        "name": "score_tools",
        "title": "Score a tool list",
        "description": (
            "Audit a list of MCP tool definitions supplied as JSON and return the "
            "quality and security score out of 100, with per-category points and "
            "findings. Nothing is started and no network is used; this grades the "
            "definitions exactly as given."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tools": {
                    "type": "array",
                    "description": "Tool definitions as returned by tools/list.",
                    "items": {"type": "object"},
                    "maxItems": 500,
                },
                "server_name": {
                    "type": "string",
                    "description": "Name to label the report with.",
                    "maxLength": 200,
                    "default": "(inline tool list)",
                },
                "instructions": {
                    "type": "string",
                    "description": "Server instructions text, if the server provides any.",
                    "maxLength": 20000,
                    "default": "",
                },
            },
            "required": ["tools"],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "score": {"type": "integer", "description": "Overall score, 0-100."},
                "grade": {"type": "string", "description": "Letter grade A-F."},
            },
            "required": ["score", "grade"],
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False,
                        "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "compare_scores",
        "title": "Compare two tool lists",
        "description": (
            "Score two MCP tool lists (before and after a change) and return the "
            "score delta overall and per category, plus findings added and "
            "resolved. Nothing is started and no network is used; this grades "
            "the definitions exactly as given, so it fits pre-commit checks."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "before_tools": {
                    "type": "array",
                    "description": "Tool definitions before the change, as returned by tools/list.",
                    "items": {"type": "object"},
                    "maxItems": 500,
                },
                "after_tools": {
                    "type": "array",
                    "description": "Tool definitions after the change, as returned by tools/list.",
                    "items": {"type": "object"},
                    "maxItems": 500,
                },
                "server_name": {
                    "type": "string",
                    "description": "Name to label both reports with.",
                    "maxLength": 200,
                    "default": "(inline tool list)",
                },
                "instructions": {
                    "type": "string",
                    "description": "Server instructions text, applied to both sides.",
                    "maxLength": 20000,
                    "default": "",
                },
            },
            "required": ["before_tools", "after_tools"],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "scoreDelta": {"type": "integer",
                               "description": "After minus before, -100 to 100."},
            },
            "required": ["scoreDelta"],
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False,
                        "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "compare_servers",
        "title": "Compare two live MCP servers",
        "description": (
            "Audit two live MCP servers and compare them side by side: overall "
            "score, per-category points, tool counts, context cost, and "
            "which one leads. Give each side exactly one of its command line "
            "(started locally over stdio) or its endpoint address. Listed "
            "tools are graded, never invoked."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "command_a": {
                    "type": "string",
                    "description": "Stdio command line for the first server.",
                    "maxLength": 2000,
                    "examples": ["python -m my_server"],
                },
                "url_a": {
                    "type": "string",
                    "description": "Streamable endpoint address of the first server.",
                    "format": "uri",
                    "maxLength": 2000,
                },
                "command_b": {
                    "type": "string",
                    "description": "Stdio command line for the second server.",
                    "maxLength": 2000,
                },
                "url_b": {
                    "type": "string",
                    "description": "Streamable endpoint address of the second server.",
                    "format": "uri",
                    "maxLength": 2000,
                },
                "timeout_seconds": {
                    "type": "number",
                    "description": "Seconds to wait for each protocol reply.",
                    "minimum": 1,
                    "maximum": 120,
                    "default": 30,
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "scoreDelta": {"type": "integer",
                               "description": "Second server minus first, -100 to 100."},
                "leader": {"type": "string",
                           "description": "Name of the higher-scoring server, or 'tie'."},
            },
            "required": ["scoreDelta", "leader"],
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False,
                        "idempotentHint": True, "openWorldHint": True},
    },
    {
        "name": "leaderboard_lookup",
        "title": "Look up the MCP Score leaderboard",
        "description": (
            "Look a server up in the bundled MCP Score leaderboard snapshot of "
            "popular servers audited live, or get the snapshot summary with "
            "the top and bottom ranks when no name is given. Matching is a "
            "case-insensitive substring search over server names."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Server name or substring to look up; omit for the summary.",
                    "maxLength": 200,
                    "examples": ["filesystem"],
                },
                "limit": {
                    "type": "integer",
                    "description": "Maximum matches to return.",
                    "minimum": 1,
                    "maximum": 25,
                    "default": 5,
                },
            },
            "required": [],
            "additionalProperties": False,
        },
        "outputSchema": {
            "type": "object",
            "properties": {
                "found": {"type": "boolean",
                          "description": "Whether at least one entry matched."},
                "results": {"type": "array",
                            "description": "Matching leaderboard entries.",
                            "items": {"type": "object"}},
            },
            "required": ["found", "results"],
        },
        "annotations": {"readOnlyHint": True, "destructiveHint": False,
                        "idempotentHint": True, "openWorldHint": False},
    },
]


def _result(req_id, result: dict) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _tool_result(payload: dict, is_error: bool = False) -> dict:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, indent=2, ensure_ascii=False)}],
        "structuredContent": payload,
        "isError": is_error,
    }


def _call_score_server(args: dict) -> dict:
    command = args.get("command")
    url = args.get("url")
    if bool(command) == bool(url):
        return _tool_result(
            {"error": "provide exactly one of 'command' or 'url'"}, is_error=True)
    timeout = args.get("timeout_seconds", 30)
    if not isinstance(timeout, (int, float)) or not 1 <= timeout <= 120:
        return _tool_result(
            {"error": "timeout_seconds must be a number between 1 and 120"}, is_error=True)
    try:
        info = fetch_server_info(
            command=shlex.split(command) if command else None,
            url=url,
            timeout=float(timeout),
        )
    except MCPClientError as exc:
        return _tool_result({"error": str(exc)}, is_error=True)
    return _tool_result(check_server(info).to_dict())


def _call_score_tools(args: dict) -> dict:
    tools = args.get("tools")
    if not isinstance(tools, list) or not all(isinstance(t, dict) for t in tools):
        return _tool_result(
            {"error": "'tools' must be an array of tool definition objects"}, is_error=True)
    info = ServerInfo(
        transport="inline",
        server_name=str(args.get("server_name") or "(inline tool list)"),
        protocol_version=PROTOCOL_VERSION,
        capabilities={"tools": {}},
        instructions=str(args.get("instructions") or ""),
        tools=tools,
    )
    return _tool_result(check_server(info).to_dict())


def _inline_report(tools: list, args: dict) -> dict:
    info = ServerInfo(
        transport="inline",
        server_name=str(args.get("server_name") or "(inline tool list)"),
        protocol_version=PROTOCOL_VERSION,
        capabilities={"tools": {}},
        instructions=str(args.get("instructions") or ""),
        tools=tools,
    )
    return check_server(info).to_dict()


def _call_compare_scores(args: dict) -> dict:
    for key in ("before_tools", "after_tools"):
        tools = args.get(key)
        if not isinstance(tools, list) or not all(isinstance(t, dict) for t in tools):
            return _tool_result(
                {"error": f"'{key}' must be an array of tool definition objects"},
                is_error=True)
    before = _inline_report(args["before_tools"], args)
    after = _inline_report(args["after_tools"], args)
    return _tool_result(compare_reports(before, after))


def _call_compare_servers(args: dict) -> dict:
    timeout = args.get("timeout_seconds", 30)
    if not isinstance(timeout, (int, float)) or not 1 <= timeout <= 120:
        return _tool_result(
            {"error": "timeout_seconds must be a number between 1 and 120"}, is_error=True)
    reports = {}
    for side in ("a", "b"):
        command = args.get(f"command_{side}")
        url = args.get(f"url_{side}")
        if bool(command) == bool(url):
            return _tool_result(
                {"error": f"provide exactly one of 'command_{side}' or 'url_{side}'"},
                is_error=True)
        try:
            info = fetch_server_info(
                command=shlex.split(command) if command else None,
                url=url, timeout=float(timeout))
        except MCPClientError as exc:
            return _tool_result({"error": f"server {side}: {exc}"}, is_error=True)
        reports[side] = check_server(info).to_dict()
    delta = compare_reports(reports["a"], reports["b"])
    name_a = (reports["a"].get("server") or {}).get("name", "a")
    name_b = (reports["b"].get("server") or {}).get("name", "b")
    leader = "tie" if delta["scoreDelta"] == 0 else (
        name_b if delta["scoreDelta"] > 0 else name_a)
    return _tool_result({"a": reports["a"], "b": reports["b"],
                         "delta": delta, "scoreDelta": delta["scoreDelta"],
                         "leader": leader})


def _call_leaderboard_lookup(args: dict) -> dict:
    name = str(args.get("name") or "").strip().lower()
    limit = args.get("limit", 5)
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 25:
        return _tool_result(
            {"error": "limit must be an integer between 1 and 25"}, is_error=True)
    summary = {
        "generated": LEADERBOARD_GENERATED,
        "servers": len(LEADERBOARD_ENTRIES),
        "median": LEADERBOARD_MEDIAN,
        "mean": LEADERBOARD_MEAN,
    }
    if not name:
        return _tool_result({
            "found": bool(LEADERBOARD_ENTRIES),
            "summary": summary,
            "results": LEADERBOARD_ENTRIES[:limit],
            "bottom": LEADERBOARD_ENTRIES[-limit:],
        })
    matches = [e for e in LEADERBOARD_ENTRIES if name in e["name"].lower()]
    return _tool_result({"found": bool(matches), "summary": summary,
                         "results": matches[:limit]})


def handle_message(msg: dict) -> dict | None:
    """Handle one JSON-RPC message; return the reply, or None for notifications."""
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        requested = str(params.get("protocolVersion", ""))
        version = requested if requested in KNOWN_PROTOCOL_VERSIONS else PROTOCOL_VERSION
        return _result(req_id, {
            "protocolVersion": version,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
            "instructions": INSTRUCTIONS,
        })
    if req_id is None:
        return None  # notification (e.g. notifications/initialized, cancelled)
    if method == "ping":
        return _result(req_id, {})
    if method == "tools/list":
        return _result(req_id, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments") or {}
        if not isinstance(args, dict):
            return _result(req_id, _tool_result(
                {"error": "'arguments' must be an object"}, is_error=True))
        if name == "score_server":
            return _result(req_id, _call_score_server(args))
        if name == "score_tools":
            return _result(req_id, _call_score_tools(args))
        if name == "compare_scores":
            return _result(req_id, _call_compare_scores(args))
        if name == "compare_servers":
            return _result(req_id, _call_compare_servers(args))
        if name == "leaderboard_lookup":
            return _result(req_id, _call_leaderboard_lookup(args))
        return _error(req_id, -32602, f"unknown tool: {name}")
    return _error(req_id, -32601, f"method not found: {method}")


def serve(stdin: TextIO | None = None, stdout: TextIO | None = None) -> int:
    """Run the MCP server on stdio until EOF. Returns a process exit code."""
    stdin = stdin if stdin is not None else sys.stdin
    stdout = stdout if stdout is not None else sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply: dict | None = _error(None, -32700, "parse error")
        else:
            if not isinstance(msg, dict):
                reply = _error(None, -32600, "invalid request")
            else:
                reply = handle_message(msg)
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0
