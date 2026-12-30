# MCP Score

![MCP Score](examples/mcp-score-badge.svg)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

**Quality and security checker for [Model Context Protocol](https://modelcontextprotocol.io) servers.**
Point it at any MCP server — stdio or HTTP — and get a score out of 100, a readable
report, a README badge, and a CI gate. Zero dependencies, pure Python standard library.

There are over 100,000 MCP servers in the official registry and almost none of them are
audited. Agents pick tools based on names and descriptions; a missing description, an
untyped parameter, or a `readOnlyHint` on a tool that executes shell commands is not a
cosmetic issue — it is how agents get misled and how users get hurt. MCP Score makes
that visible in one command.

## Quick start

```bash
pip install mcp-score

# Audit a stdio server
mcp-score check --command "npx -y @modelcontextprotocol/server-filesystem /tmp"

# Audit a remote server (Streamable HTTP)
mcp-score check --url https://example.com/mcp

# Machine-readable output and a CI gate
mcp-score check --command "python -m my_server" --json
mcp-score check --command "python -m my_server" --min-score 80   # exit 2 below 80

# Generate a badge for your README
mcp-score badge --command "python -m my_server" --output mcp-score-badge.svg
```

No install? `pipx run mcp-score check --command "..."` works too.

> PyPI release is in progress. Until it lands, install from GitHub:
> `pip install git+https://github.com/banderBR/mcp-score`

## Example report

Real output from auditing the official filesystem server
(`@modelcontextprotocol/server-filesystem`, 18 tools):

```text
MCP Score — secure-filesystem-server 2.6.0
transport: stdio · protocol: 2025-03-26 · tools: 18 · prompts: 0 · resources: 0
estimated context cost of tool list: ~3188 tokens

Documentation      ████████████████░░░░ 24/30
Schema quality     █████████████████░░░ 21.2/25
Security           ██████████████░░░░░░ 21/30
Spec compliance    ████████████████████ 15/15

SCORE  81/100  (grade B)

Findings:
  ⚠ warning: No server instructions provided in initialize response.
  · info [write_file]: Capability: file writing (annotated, so clients can gate it).
  · info [delete_file]: Capability: file deletion (annotated, so clients can gate it).
  …
```

The official memory server scores **89/100 (B)**. Full reports live in
[`examples/`](examples/).

## What it checks

| Category | Points | What is measured |
|---|---:|---|
| Documentation | 30 | Server instructions, a description on every tool, descriptions long enough to say what/when/side-effects, documented parameters |
| Schema quality | 25 | Typed parameters, constraints (`enum`, `minimum`, `pattern`, `default`, …), `required` lists, tool annotations, `outputSchema` |
| Security | 30 | Dangerous capabilities (command execution, file deletion/writing, network, credentials, DB mutation), whether they are annotated so clients can gate them, misleading or contradictory annotations, instruction-steering language in descriptions (prompt injection), invisible/bidi characters hiding instructions, credential-shaped schema defaults, unconstrained path/command parameters |
| Spec compliance | 15 | Known protocol version, server name/version, sane unique tool names (including names that differ only by case/punctuation), list calls that actually work |

It also estimates the **context cost** of your tool list in tokens — the tax every
agent pays on every request just to see your tools.

Grades: **A** ≥ 90 · **B** ≥ 80 · **C** ≥ 70 · **D** ≥ 55 · **F** < 55.

## Use it inside your agent (MCP-server mode)

MCP Score is itself an MCP server, so your agent can audit other servers
without leaving the chat:

```bash
mcp-score serve
```

Add it to any MCP client config:

```json
{
  "mcpServers": {
    "mcp-score": {
      "command": "mcp-score",
      "args": ["serve"]
    }
  }
}
```

Or without installing first: `"command": "pipx", "args": ["run", "mcp-score", "serve"]`.

Tools exposed:

- **`score_server`** — audit a server by stdio `command` or HTTP `url`; returns the
  full score, categories, and findings as structured content.
- **`score_tools`** — audit a tool list you already have as JSON; nothing is
  started and no network is used.

Auditing never invokes the audited server's tools. Note that `score_server`
starts the command it is given, exactly like the CLI — only point it at
servers you trust enough to run. (For the record: MCP Score scores itself
**100/100, grade A**.)

## Leaderboard

Score a list of servers and render a ranked Markdown table:

```bash
# Live audits from an entries file: [{"name": "...", "command": "..."}, {"name": "...", "url": "..."}]
mcp-score leaderboard --entries examples/leaderboard-entries.json --output LEADERBOARD.md

# Or rank saved reports without re-auditing
mcp-score leaderboard --reports-dir examples --output examples/LEADERBOARD.md
```

Servers that fail to answer are listed with their error — never dropped,
never given an invented score.

## GitHub Action

Add a score gate and a PR comment to your server's CI:

```yaml
# .github/workflows/mcp-score.yml
name: MCP Score
on: [push, pull_request]
jobs:
  score:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4   # if your server needs Node
      - uses: banderBR/mcp-score@v1
        with:
          command: "node dist/index.js"
          min-score: "80"
          comment: "true"
```

Inputs: `command` or `url`, `min-score`, `badge-path`, `comment`.
Outputs: `score`, `grade`. The Markdown report is also written to the job summary.

## Badge

```bash
mcp-score badge --command "python -m my_server" --output mcp-score-badge.svg
```

Commit the SVG and reference it from your README:

```markdown
![MCP Score](mcp-score-badge.svg)
```

Regenerate it in CI with the Action's `badge-path` input so it never goes stale.

## Library use

```python
from mcp_score import fetch_server_info, check_server

info = fetch_server_info(command=["python", "-m", "my_server"])
report = check_server(info)
print(report.score, report.grade)
print(report.to_dict())          # JSON-ready
for f in report.findings:
    print(f.severity, f.tool, f.message)
```

## How it works

MCP Score speaks just enough MCP to audit: `initialize`, `tools/list`, `prompts/list`,
`resources/list`, over stdio or Streamable HTTP (JSON and SSE replies). It never calls
your tools. Scoring rules are deterministic and documented above — no LLM judging, no
network calls besides the server you point it at.

## Contributing

Issues and PRs welcome. Especially useful:

- New checks with a real server that demonstrates the problem
- Scoring calibration: servers you think are scored unfairly, with reasons
- Reports from auditing popular servers (add them to `examples/`)

Run the tests with `python -m unittest discover -s tests`.

## License

[MIT](LICENSE)
