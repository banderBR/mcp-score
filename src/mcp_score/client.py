"""Minimal MCP client over stdio and Streamable HTTP.

Implements just enough of the Model Context Protocol to audit a server:
initialize handshake, tools/list, prompts/list, resources/list.
No third-party dependencies — standard library only.
"""

from __future__ import annotations

import http.client
import json
import os
import re
import subprocess
import threading
import urllib.error
import urllib.parse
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
    # Remote audits: the endpoint that actually answered (may differ from
    # the pasted site link after discovery) and every endpoint tried.
    endpoint_url: str = ""
    tried_endpoints: list = field(default_factory=list)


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
        # Our calls are read-only (initialize + list), so retrying a
        # truncated/reset response is safe and often succeeds.
        last_exc: Exception | None = None
        for _attempt in range(5):
            req = urllib.request.Request(self.url, data=data, headers=headers,
                                         method="POST")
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
            except (http.client.IncompleteRead, ConnectionResetError) as exc:
                last_exc = exc
                continue
            except (urllib.error.URLError, OSError,
                    http.client.HTTPException) as exc:
                raise MCPClientError(f"cannot reach {self.url}: {exc}") from exc
        raise MCPClientError(f"cannot reach {self.url}: {last_exc}")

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


# ---------------------------------------------------------------------------
# Endpoint discovery: paste the site link OR the direct MCP endpoint.
# Same-origin only, so auth headers never leak to a hinted third party.
# ---------------------------------------------------------------------------

COMMON_PATHS = ["/mcp", "/sse", "/mcp/sse", "/api/mcp", "/v1/mcp",
                "/.well-known/mcp"]
DISCOVERY_DOCS = ["/.well-known/mcp.json", "/.well-known/mcp", "/llms.txt"]
_HINT_RE = re.compile(
    r"(https?://[^\s\"'<>()\[\]{}]+|/[A-Za-z0-9._~%/-]*(?:mcp|sse)[A-Za-z0-9._~%/-]*)",
    re.IGNORECASE)


def is_endpoint_like(url: str) -> bool:
    return bool(re.search(r"(^|/)(mcp|sse)(/|$)",
                          urllib.parse.urlsplit(url).path, re.IGNORECASE))


def _norm(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path,
                                    parts.query, ""))


def candidate_endpoints(pasted: str, hints: list[str] | None = None) -> list[str]:
    """Endpoints to try after the pasted URL itself fails: hinted ones,
    then /mcp beside progressively stripped parent paths, then the
    common paths at the origin root. Same origin only, deduped."""
    base = urllib.parse.urlsplit(pasted)
    origin = f"{base.scheme}://{base.netloc}"
    out: list[str] = []
    seen: set[str] = set()

    def add(url: str) -> None:
        try:
            absolute = _norm(urllib.parse.urljoin(pasted, url))
        except ValueError:
            return
        parts = urllib.parse.urlsplit(absolute)
        if f"{parts.scheme}://{parts.netloc}" != origin or absolute in seen:
            return
        seen.add(absolute)
        out.append(absolute)

    for hint in hints or []:
        add(hint)
    segs = [seg for seg in base.path.split("/") if seg]
    for i in range(len(segs) - 1, 0, -1):
        add(origin + "/" + "/".join(segs[:i]) + "/mcp")
    for path in COMMON_PATHS:
        add(origin + path)
    return [u for u in out if u != _norm(pasted)]


def extract_hints(text: str, base_url: str) -> list[str]:
    """Endpoint hints from HTML / llms.txt text: URLs or root-relative
    paths mentioning mcp/sse (links, <code>, meta, JSON-LD — all text)."""
    found: list[str] = []
    for match in _HINT_RE.finditer((text or "")[:600_000]):
        raw = match.group(1).rstrip(".,;:!?")
        if not re.search(r"(mcp|sse)", raw, re.IGNORECASE):
            continue
        if re.search(r"github\.com|npmjs\.com|pypi\.org|modelcontextprotocol\.io",
                     raw, re.IGNORECASE):
            continue
        absolute = _norm(urllib.parse.urljoin(base_url, raw))
        if absolute not in found:
            found.append(absolute)
        if len(found) >= 8:
            break
    return found


def hints_from_json(text: str, base_url: str) -> list[str]:
    """Well-known JSON in any shape: {endpoint}, {mcp:{url}},
    {servers:[{url,transport}]}, … Falls back to text scanning."""
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return extract_hints(text, base_url)
    out: list[str] = []

    def walk(value, depth: int) -> None:
        if depth > 6 or len(out) >= 8:
            return
        if isinstance(value, str):
            if re.match(r"^(https?://|/)", value) and re.search(
                    r"(mcp|sse)", value, re.IGNORECASE):
                out.append(_norm(urllib.parse.urljoin(base_url, value)))
        elif isinstance(value, list):
            for item in value:
                walk(item, depth + 1)
        elif isinstance(value, dict):
            for item in value.values():
                walk(item, depth + 1)

    walk(data, 0)
    return out


def _fetch_text(url: str, timeout: float, headers: dict | None) -> str:
    req_headers = {"Accept": "text/html,application/json,text/plain",
                   "User-Agent": f"mcp-score/{CLIENT_INFO['version']}"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if "text/event-stream" in (resp.headers.get("Content-Type") or ""):
                return ""
            return resp.read(600_000).decode("utf-8", "replace")
    except (urllib.error.URLError, OSError, http.client.HTTPException):
        return ""


def _gather_hints(pasted: str, timeout: float,
                  headers: dict | None) -> list[str]:
    base = urllib.parse.urlsplit(pasted)
    origin = f"{base.scheme}://{base.netloc}"
    docs = [pasted] + [origin + path for path in DISCOVERY_DOCS]
    hints: list[str] = []
    for doc in dict.fromkeys(docs):
        text = _fetch_text(doc, min(timeout, 6.0), headers)
        if not text:
            continue
        found = (hints_from_json(text, doc)
                 if doc.endswith(".json") or text.lstrip()[:1] in "[{"
                 else extract_hints(text, doc))
        for hint in found:
            if hint not in hints:
                hints.append(hint)
    return hints


def _collect(transport, info: ServerInfo) -> ServerInfo:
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
    return info


def fetch_server_info(
    command: list[str] | None = None,
    url: str | None = None,
    timeout: float = 30.0,
    headers: dict | None = None,
    env: dict | None = None,
    on_discovery=None,
) -> ServerInfo:
    """Connect to an MCP server and collect everything the checker needs.

    For URLs, paste either the site link or the direct MCP endpoint:
    if initialize fails at the pasted URL, discovery tries hinted
    endpoints (page links, /.well-known/mcp.json, /llms.txt) and the
    common paths (/mcp, /sse, …) on the same origin. A direct endpoint
    that demands authentication is a real answer and stops discovery.
    ``on_discovery(message)`` receives progress lines if given.
    """
    if bool(command) == bool(url):
        raise MCPClientError("provide exactly one of command or url")
    if command:
        transport = _StdioTransport(command, timeout, env=env)
        info = ServerInfo(transport="stdio")
        try:
            return _collect(transport, info)
        finally:
            transport.close()

    assert url is not None
    tried: list[str] = []

    def attempt(endpoint: str, attempt_timeout: float) -> ServerInfo:
        tried.append(endpoint)
        transport = _HttpTransport(endpoint, attempt_timeout, headers)
        info = ServerInfo(transport="http", endpoint_url=endpoint)
        try:
            result = transport.call("initialize", _init_params(), 1)
        except MCPClientError:
            transport.close()
            raise
        # Endpoint answered: give listing calls the full timeout.
        transport.timeout = timeout
        try:
            _fill_from_initialize(info, result)
            transport.send(_notification("notifications/initialized"))
            caps = info.capabilities
            for cap, method, key in (("tools", "tools/list", "tools"),
                                     ("prompts", "prompts/list", "prompts"),
                                     ("resources", "resources/list", "resources")):
                if cap in caps:
                    try:
                        setattr(info, key,
                                transport.call(method, {}, 2).get(key) or [])
                    except MCPClientError as exc:
                        info.errors.append(str(exc))
        finally:
            transport.close()
        info.tried_endpoints = list(tried)
        return info

    try:
        return attempt(url, min(timeout, 15.0))
    except MCPClientError as first_err:
        if "HTTP 401" in str(first_err) or "HTTP 403" in str(first_err):
            if is_endpoint_like(url):
                raise
        if on_discovery:
            on_discovery("Searching for the MCP endpoint…")
        hints = _gather_hints(url, timeout, headers)
        last_err: MCPClientError = first_err
        errors = [str(first_err)]
        for candidate in candidate_endpoints(url, hints)[:14]:
            if on_discovery:
                on_discovery(f"Searching for the MCP endpoint… trying "
                             f"{urllib.parse.urlsplit(candidate).path}")
            try:
                info = attempt(candidate, min(timeout, 8.0))
            except MCPClientError as exc:
                last_err = exc
                errors.append(str(exc))
                if ("HTTP 401" in str(exc) or "HTTP 403" in str(exc)) \
                        and is_endpoint_like(candidate):
                    raise MCPClientError(
                        f"found the MCP endpoint at {candidate} but it "
                        f"requires authentication ({exc}). Pass credentials "
                        f"with --header or --bearer-env.") from exc
                continue
            if on_discovery:
                on_discovery(f"Found it: {candidate}")
            return info
        tried_list = "\n".join(f"  - {u}" for u in tried)
        answered = any("HTTP " in e or "no JSON-RPC" in e for e in errors)
        if answered:
            headline = (f"This site doesn't seem to have an MCP server: "
                        f"could not find an MCP endpoint from {url}. "
                        f"Most normal websites don't have one.")
        else:
            headline = (f"Could not reach {url} (offline, wrong URL, or "
                        f"blocked) — could not find an MCP endpoint.")
        raise MCPClientError(
            f"{headline} Tried:\n{tried_list}\n"
            f"Paste either the site link or the direct MCP endpoint "
            f"(it often ends in /mcp). Last error: {last_err}") from last_err
