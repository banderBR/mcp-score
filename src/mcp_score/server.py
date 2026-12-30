"""MCP-server mode: expose MCP Score itself as an MCP server over stdio.

Run with ``mcp-score serve``. Any MCP client can then ask an agent to audit
another server, or audit a raw tool list inline, without leaving the chat.

Tools:
  - ``score_server``: audit a server by stdio command line or HTTP endpoint.
  - ``score_tools``: audit a tool list supplied directly as JSON.
  - ``compare_scores``: score two tool lists (before/after) and return deltas.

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

SERVER_INFO = {"name": "mcp-score", "version": __version__}
INSTRUCTIONS = (
    "Use score_server to audit an MCP server by its stdio command line or HTTP "
    "endpoint, or score_tools to audit a tool list you already have as JSON. "
    "Use compare_scores to see how a tool-list change moved the score. "
    "All return a score out of 100 across documentation, schema quality, "
    "security, and spec compliance, with findings you can act on. Auditing "
    "never invokes the audited server's tools."
)

TOOLS = [
    {
        "name": "score_server",
        "title": "Score an MCP server",
        "description": (
            "Audit an MCP server and return its quality and security score out of 100, "
            "with per-category points and findings. Provide exactly one of 'command' "
            "(a stdio server command line, started locally) or 'url' (a Streamable "
            "HTTP endpoint). The audited server's tools are listed, never invoked."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "Stdio server command line, e.g. 'npx -y @modelcontextprotocol/server-filesystem /tmp'.",
                    "maxLength": 2000,
                },
                "url": {
                    "type": "string",
                    "description": "Streamable HTTP endpoint of the server to audit.",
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
