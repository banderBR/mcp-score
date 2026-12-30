<!-- mcp-name: io.github.banderBR/mcp-score -->
# MCP Score

![MCP Score](examples/mcp-score-badge.svg)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

**Audit any MCP server in one command. Get a quality and security score out of 100.**

```bash
pip install git+https://github.com/banderBR/mcp-score   # PyPI release in progress
mcp-score check --command "npx -y @modelcontextprotocol/server-filesystem /tmp"
# → SCORE  81/100  (grade B), with findings you can act on
```

Zero dependencies. Pure Python standard library. Works over stdio and
Streamable HTTP, as a CLI, a GitHub Action, a README badge, and — since
v0.2.0 — as an MCP server your agent can call itself.

## Why

[Model Context Protocol](https://modelcontextprotocol.io) servers are being
connected to agents faster than anyone audits them. Agents pick tools based on
names and descriptions, so a missing description, an untyped parameter,
invisible characters hiding instructions, or a `readOnlyHint` on a tool that
executes shell commands is not a cosmetic issue — it is how agents get misled
and how users get hurt. MCP Score makes that visible in one command, before
you trust a server or ship your own.

## Quick start

```bash
# Audit a stdio server
mcp-score check --command "npx -y @modelcontextprotocol/server-filesystem /tmp"

# Audit a remote server (Streamable HTTP)
mcp-score check --url https://example.com/mcp

# Machine-readable output and a CI gate
mcp-score check --command "python -m my_server" --json
mcp-score check --command "python -m my_server" --min-score 80   # exit 2 below 80

# Shareable standalone HTML report (no external assets)
mcp-score check --command "python -m my_server" --html report.html

# Ranked fixes: what to change first to raise the score
mcp-score check --command "python -m my_server" --fix

# Generate a badge for your README
mcp-score badge --command "python -m my_server" --output mcp-score-badge.svg
```

Install today from GitHub (above). Once the PyPI release lands,
`pip install mcp-score` and `pipx run mcp-score check --command "..."` work
the same way. Requires Python 3.10+.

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

The official memory server scores **89/100 (B)**. Full reports and a
leaderboard live in [`examples/`](examples/).

## What it checks

| Category | Points | What is measured |
|---|---:|---|
| Documentation | 30 | Server instructions, a description on every tool, descriptions long enough to say what/when/side-effects, documented parameters, no copy-pasted or bloated descriptions |
| Schema quality | 25 | Typed parameters, constraints (`enum`, `minimum`, `pattern`, `default`, …), `required` lists that name real parameters, array `items` schemas, tool annotations, `outputSchema` |
| Security | 30 | Dangerous capabilities (command execution, file deletion/writing, network, credentials, DB mutation), whether they are annotated so clients can gate them, misleading or contradictory annotations, instruction-steering language in descriptions (prompt injection), invisible/bidi characters hiding instructions, credential-shaped schema defaults, unconstrained path/command parameters |
| Spec compliance | 15 | Known protocol version, server name/version, sane unique tool names (including names that differ only by case/punctuation), list calls that actually work |

It also estimates the **context cost** of your tool list in tokens — the tax
every agent pays on every request just to see your tools.

Grades: **A** ≥ 90 · **B** ≥ 80 · **C** ≥ 70 · **D** ≥ 55 · **F** < 55.

Scoring is deterministic and documented above — no LLM judging, no network
calls besides the server you point it at, and auditing never invokes the
audited server's tools.

## How it compares

| | MCP Score | Manual review | Registry listing |
|---|---|---|---|
| Time | One command | Hours, if it happens | — |
| Security annotations checked | Yes, incl. misleading `readOnlyHint` | If the reviewer thinks of it | No |
| Prompt-injection text in descriptions | Flagged | Easy to miss | No |
| Context-cost estimate | Yes | No | No |
| CI gate + badge | Yes | No | No |
| Runtime behavior / sandboxing | **No** — protocol-level checks only | Sometimes | No |

MCP Score is a linter, not a sandbox: it grades what a server *declares*.
A high score means the declarations are clear, typed, and honestly annotated —
it is not a guarantee about what the server does at runtime.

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

Tools exposed:

- **`score_server`** — audit a server by stdio `command` or HTTP `url`; returns
  the full score, categories, and findings as structured content.
- **`score_tools`** — audit a tool list you already have as JSON; nothing is
  started and no network is used.

Note that `score_server` starts the command it is given, exactly like the
CLI — only point it at servers you trust enough to run. (For the record:
MCP Score scores itself **100/100, grade A**.)

A [`server.json`](server.json) manifest is included for the official MCP
Registry; registration follows the PyPI release.

## GitHub Action

Add a score gate and a PR comment to your server's CI. Copy
[`examples/github-action-workflow.yml`](examples/github-action-workflow.yml)
to `.github/workflows/mcp-score.yml`, or write it inline:

```yaml
name: MCP Score
on: [push, pull_request]
jobs:
  score:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: write   # only needed for comment: "true"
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
Outputs: `score`, `grade`. The Markdown report is also written to the job
summary. The Action installs MCP Score from its own checkout, so it works
whether or not the PyPI release has landed.

## Badge

```bash
mcp-score badge --command "python -m my_server" --output mcp-score-badge.svg
```

Commit the SVG and reference it from your README:

```markdown
![MCP Score](mcp-score-badge.svg)
```

Regenerate it in CI with the Action's `badge-path` input so it never goes
stale. A badge tells users your server was audited — and what it scored —
before they install it.

## Scored servers

We audited 14 popular MCP servers live on 2026-12-30 — reproduce it
yourself with the entries file in [`examples/`](examples/):

| Server | Score | Grade |
|---|---:|:---:|
| sequential-thinking (official) | 91/100 | A |
| memory (official) | 89/100 | B |
| time (official) | 89/100 | B |
| fetch (official) | 87/100 | B |
| filesystem (official) | 81/100 | B |
| everything (official) | 74/100 | C |
| context7 (Upstash) | 73/100 | C |
| git (official) | 73/100 | C |
| puppeteer (official) | 73/100 | C |
| playwright (Microsoft) | 69/100 | D |
| chrome-devtools (Google) | 66/100 | D |
| postgres (official) | 66/100 | D |
| github (official) | 46/100 | F |

Brave Search could not be audited without an API key and is listed as
such in the full table — failures are shown, never given invented scores.

Full table with category breakdowns and context costs:
[`examples/LEADERBOARD.md`](examples/LEADERBOARD.md). Want your server
scored and listed? Open an issue with its install command.

## Configuration

Drop a `mcp-score.toml` next to your server (auto-discovered, or pass
`--config PATH`):

```toml
min-score = 80
ignore = ["doc.undocumented-parameter", "schema.additional-properties"]
```

`min-score` is the CI gate when `--min-score` is not passed. `ignore`
suppresses findings by rule code (every finding carries one, in text,
JSON, and `--fix` output) and adds their points back — for rules you have
consciously accepted.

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

## FAQ

**Does it call my tools?** No. It speaks just enough MCP to audit:
`initialize`, `tools/list`, `prompts/list`, `resources/list`, over stdio or
Streamable HTTP (JSON and SSE replies).

**Is a high score a safety guarantee?** No — see "How it compares" above.
It grades declarations, not runtime behavior.

**My score looks unfair. What now?** Run with `--fix` to see the ranked
fixes and what each is worth. If a rule genuinely does not apply to your
server, ignore its code in `mcp-score.toml`. Still unfair? Open an issue
with the report and your reasoning; scoring calibration feedback is
explicitly welcome.

**Why zero dependencies?** So it runs anywhere Python 3.10+ runs, installs
in seconds, and adds no supply-chain surface to your CI.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Especially useful: new checks with a
real server that demonstrates the problem, scoring-calibration reports, and
audits of popular servers for `examples/`.

Run the tests with `python -m unittest discover -s tests`.

## License

[MIT](LICENSE)
