# Security policy

MCP Score audits other servers, so its own trustworthiness matters.

## What the tool does and does not do

- Auditing speaks `initialize`, `tools/list`, `prompts/list`, and
  `resources/list` to the target server. It **never invokes the audited
  server's tools**.
- `mcp-score check --command ...` and the `score_server` MCP tool **start
  the command they are given**, exactly like running the server yourself.
  Only audit servers you trust enough to run. For untrusted servers, audit
  a saved tool list with `score_tools`, or run the audit in a sandbox/VM.
- The tool makes no network calls besides the target you specify, sends no
  telemetry, and has zero runtime dependencies.

## Reporting a vulnerability

If you find a security issue in MCP Score itself — for example, a crafted
server response that crashes the checker, escapes the audit, or leaks data —
please report it privately via GitHub's
[private vulnerability reporting](https://github.com/banderBR/mcp-score/security/advisories/new)
instead of a public issue. You should get a response within a few days.

Please do not include real credentials in reports or example files. The
checker flags credential-shaped schema defaults; test fixtures must use
obviously fake values.
