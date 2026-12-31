"""Minimal MCP client over stdio and Streamable HTTP.

Implements just enough of the Model Context Protocol to audit a server:
initialize handshake, tools/list, prompts/list, resources/list.
No third-party dependencies — standard library only.
"""

from __future__ import annotations

import http.client
import json
import os
import subprocess
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass, field

PROTOCOL_VERSION = "2025-03-26"
CLIENT_INFO = {"name": "mcp-score", "version": "0.10.0"}


class MCPClientError(Exception):
    """Raised when a server cannot be reached or speaks invalid MCP."""


@dataclass
class ServerInfo:
    transport: str
    server_name: str = ""
    server_version: str = ""
    protocol_version: str = ""
    capabilities: dict = field(default_factory=dict)
    instructions: str = ""
    tools: list = field(default_factory=list)
    prompts: list = field(default_factory=list)
    resources: list = field(default_factory=list)
    errors: list = field(default_factory=list)


def _request(method: str, params: dict | None, req_id: int) -> dict:
    msg = {"jsonrpc": "2.0", "id": req_id, "method": method}
    if params is not None:
        msg["params"] = params
    return msg


def _notification(method: str) -> dict:
    return {"jsonrpc": "2.0", "method": method}


def _init_params() -> dict:
    return {
        "protocolVersion": PROTOCOL_VERSION,
        "capabilities": {},
        "clientInfo": CLIENT_INFO,
    }


def _fill_from_initialize(info: ServerInfo, result: dict) -> None:
    server_info = result.get("serverInfo") or {}
    info.server_name = str(server_info.get("name", ""))
    info.server_version = str(server_info.get("version", ""))
    info.protocol_version = str(result.get("protocolVersion", ""))
    info.capabilities = result.get("capabilities") or {}
    info.instructions = str(result.get("instructions", "") or "")


class _StdioTransport:
    def __init__(self, command: list[str], timeout: float,
                 env: dict | None = None):
        self.timeout = timeout
        try:
            self.proc = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                env={**os.environ, **env} if env else None,
            )
        except FileNotFoundError as exc:
            raise MCPClientError(f"command not found: {command[0]}") from exc
        self._stderr_lines: list[str] = []
        self._stderr_thread = threading.Thread(target=self._drain_stderr, daemon=True)
        self._stderr_thread.start()

    def _drain_stderr(self) -> None:
        assert self.proc.stderr is not None
        for line in self.proc.stderr:
            self._stderr_lines.append(line.rstrip())
            if len(self._stderr_lines) > 50:
                self._stderr_lines.pop(0)

    def send(self, message: dict) -> None:
        assert self.proc.stdin is not None
        try:
            self.proc.stdin.write(json.dumps(message) + "\n")
            self.proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise MCPClientError(f"server closed stdin: {exc}") from exc

    def call(self, method: str, params: dict | None, req_id: int) -> dict:
        self.send(_request(method, params, req_id))
        result: dict = {}

        def reader() -> None:
            assert self.proc.stdout is not None
            for line in self.proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if msg.get("id") == req_id:
                    result.update(msg)
                    return

        thread = threading.Thread(target=reader, daemon=True)
        thread.start()
        thread.join(self.timeout)
        if thread.is_alive():
            raise MCPClientError(f"timed out after {self.timeout:g}s waiting for {method}")
        if not result:
            tail = "; ".join(self._stderr_lines[-3:])
            tail = tail.replace(os.path.expanduser("~"), "~")
            raise MCPClientError(f"server exited before answering {method}. stderr: {tail}")
        if "error" in result:
            err = result["error"] or {}
            raise MCPClientError(f"{method} returned error {err.get('code')}: {err.get('message')}")
        return result.get("result") or {}

    def close(self) -> None:
        try:
            if self.proc.stdin:
                self.proc.stdin.close()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            self.proc.kill()


class _HttpTransport:
    """Streamable HTTP transport (single endpoint, JSON or SSE replies)."""

    def __init__(self, url: str, timeout: float, headers: dict | None = None):
        self.url = url
        self.timeout = timeout
        self.headers = {"Content-Type": "application/json",
                        "Accept": "application/json, text/event-stream",
                        # Identify ourselves: some endpoints 403 the default
                        # urllib user agent as bot traffic.
                        "User-Agent": f"mcp-score/{CLIENT_INFO['version']}"}
        if headers:
            self.headers.update(headers)
        self.session_id: str | None = None

    def _post(self, message: dict) -> tuple[int, dict, str]:
        data = json.dumps(message).encode()
        headers = dict(self.headers)
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        req = urllib.request.Request(self.url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", "replace")
                return resp.status, dict(resp.headers), body
        except urllib.error.HTTPError as exc:
            try:
                body = exc.read().decode("utf-8", "replace")
            except (http.client.HTTPException, OSError):
                body = ""
            return exc.code, dict(exc.headers or {}), body
        except (urllib.error.URLError, OSError, http.client.HTTPException) as exc:
            raise MCPClientError(f"cannot reach {self.url}: {exc}") from exc

    def send(self, message: dict) -> None:
        self._post(message)

    def call(self, method: str, params: dict | None, req_id: int) -> dict:
        status, headers, body = self._post(_request(method, params, req_id))
        session = headers.get("Mcp-Session-Id") or headers.get("mcp-session-id")
        if session:
            self.session_id = session
        if status >= 400:
            raise MCPClientError(f"{method} failed with HTTP {status}: {body[:200]}")
        msg = self._parse_body(body, req_id)
        if msg is None:
            raise MCPClientError(f"no JSON-RPC response for {method} (HTTP {status})")
        if "error" in msg:
            err = msg["error"] or {}
            raise MCPClientError(f"{method} returned error {err.get('code')}: {err.get('message')}")
        return msg.get("result") or {}

    @staticmethod
    def _parse_body(body: str, req_id: int) -> dict | None:
        body = body.strip()
        if not body:
            return None
        try:
            parsed = json.loads(body)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
        # Server-Sent Events framing: data: {...} lines
        for line in body.splitlines():
            line = line.strip()
            if line.startswith("data:"):
                try:
                    parsed = json.loads(line[5:].strip())
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, dict) and parsed.get("id") == req_id:
                    return parsed
        return None

    def close(self) -> None:
        pass


def fetch_server_info(
    command: list[str] | None = None,
    url: str | None = None,
    timeout: float = 30.0,
    headers: dict | None = None,
    env: dict | None = None,
) -> ServerInfo:
    """Connect to an MCP server and collect everything the checker needs."""
    if bool(command) == bool(url):
        raise MCPClientError("provide exactly one of command or url")
    transport = _StdioTransport(command, timeout, env=env) if command else _HttpTransport(url, timeout, headers)  # type: ignore[arg-type]
    info = ServerInfo(transport="stdio" if command else "http")
    try:
        result = transport.call("initialize", _init_params(), 1)
        _fill_from_initialize(info, result)
        transport.send(_notification("notifications/initialized"))

        caps = info.capabilities
        if "tools" in caps:
            try:
                info.tools = transport.call("tools/list", {}, 2).get("tools") or []
            except MCPClientError as exc:
                info.errors.append(str(exc))
        if "prompts" in caps:
            try:
                info.prompts = transport.call("prompts/list", {}, 3).get("prompts") or []
            except MCPClientError as exc:
                info.errors.append(str(exc))
        if "resources" in caps:
            try:
                info.resources = transport.call("resources/list", {}, 4).get("resources") or []
            except MCPClientError as exc:
                info.errors.append(str(exc))
    finally:
        transport.close()
    return info
