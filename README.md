<!-- mcp-name: io.github.banderBR/mcp-score -->
# MCP Score

![MCP Score](examples/mcp-score-badge.svg)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![Tests: 159](https://img.shields.io/badge/tests-159-brightgreen.svg)](#contributing)
[![banderBR/mcp-scoreMCPserver](https://glama.ai/mcp/servers/banderBR/mcp-score/badge)](https://glama.ai/mcp/servers/banderBR/mcp-score)

**Audit any MCP server in one command. Get a quality and security score out of 100.**

[![MCP Score — 128 servers audited, median 72/100, only 4 reach grade A](assets/hero.svg)](https://mcp-score.pages.dev)

| 🌐 Try it now | ⌨️ Install the CLI | 🏷️ Claim your score |
|---|---|---|
| Paste a server link at **[mcp-score.pages.dev](https://mcp-score.pages.dev)** — no install. Leaderboard of 128 audited servers, side-by-side compare, fix plan, 9 languages. | `pip install git+https://github.com/banderBR/mcp-score` then audit any stdio or HTTP server (below). | On the leaderboard? Open your server's page and copy a README badge or embed widget that links back to your score. [How ↓](#claim-your-score) |

```bash
pip install git+https://github.com/banderBR/mcp-score
mcp-score check --command "npx -y @modelcontextprotocol/server-filesystem /tmp"
# → SCORE  81/100  (grade B), with findings you can act on
```

> ⚠️ **Not on PyPI under this name.** The plain `mcp-score` name is not available on PyPI
> (too similar to an existing package), so `pip install mcp-score` does
> **not** install this tool. Install from GitHub as above; the PyPI
> package will be `mcp-score-cli`.

Zero dependencies. Pure Python standard library. Works over stdio and
Streamable HTTP, as a CLI, a GitHub Action, a README badge, and — since
v0.2.0 — as an MCP server your agent can call itself.

**We audited 128 popular MCP servers live: 98 scored, median 72, only 4
in the A band.** Full table: [`examples/LEADERBOARD.md`](examples/LEADERBOARD.md).

[![The MCP Score leaderboard: grade distribution and top-ranked servers](https://mcp-score.pages.dev/screenshot-leaderboard.png)](https://mcp-score.pages.dev/#/leaderboard)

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
mcp-score check --url https://example.com        # site link — discovery finds /mcp
mcp-score check --url https://example.com/mcp    # direct endpoint also works

# Machine-readable output and a CI gate
mcp-score check --command "python -m my_server" --json
mcp-score check --command "python -m my_server" --min-score 80   # exit 2 below 80

# Shareable standalone HTML report: grade ring, findings grouped by
# severity, light/dark, no external assets (sample: examples/sample-report.html)
mcp-score check --command "python -m my_server" --html report.html

# Ranked fixes: what to change first to raise the score
mcp-score check --command "python -m my_server" --fix

# Action plan: Now/Next/Later checklist with effort estimates, projected
# score after each group, drafted example fixes, and copy-paste JSON patches
mcp-score plan --command "python -m my_server"
mcp-score plan --from-report baseline.json --markdown   # plan from a saved report

# Catch regressions: diff against a committed baseline report
mcp-score check --command "python -m my_server" --json > baseline.json
mcp-score diff baseline.json --command "python -m my_server" --max-drop 0

# Record every audit and watch the trend
mcp-score check --command "python -m my_server" --history scores.json
mcp-score history scores.json

# Generate a badge for your README
mcp-score badge --command "python -m my_server" --output mcp-score-badge.svg

# Scaffold config + CI workflow in your server repo (prints badge snippet)
mcp-score init --command "python -m my_server" --min-score 80

# CI-native reports: GitHub code scanning (SARIF) and test reporters (JUnit)
mcp-score check --command "python -m my_server" --sarif mcp-score.sarif
mcp-score check --command "python -m my_server" --junit mcp-score-junit.xml

# Re-score on every save while you fix findings
mcp-score check --command "python -m my_server" --watch --fix

# Gate presets + per-category floors (a high total can't hide weak security)
mcp-score check --command "python -m my_server" --preset strict
mcp-score check --command "python -m my_server" --fail-on security=85 --fail-on documentation=70

# Compare two servers live, side by side
mcp-score compare --command-a "npx -y server-a" --url-b https://example.com/mcp --markdown

# Remote server with auth, token kept out of shell history
MCP_TOKEN=… mcp-score check --url https://example.com/mcp --bearer-env MCP_TOKEN

# JSON Schema for the report format (schemaVersion 1)
mcp-score schema > report.schema.json
```

Install from GitHub (above); requires Python 3.10+. There is no PyPI
release of this project yet — do not `pip install mcp-score` expecting
this tool (that name is unavailable on PyPI); the package name will be
`mcp-score-cli`.
`pipx install git+https://github.com/banderBR/mcp-score` works if you
prefer pipx.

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
| Documentation | 30 | Server instructions, a description on every tool, descriptions long enough to say what/when/side-effects, documented parameters, no copy-pasted, near-identical, or bloated descriptions, parameter examples |
| Schema quality | 25 | Typed parameters, constraints (`enum`, `minimum`, `pattern`, `default`, …), enum quality (no single-value, oversized, mixed-type, or boolean enums), `required` lists that name real parameters without making everything mandatory, array `items` schemas, tool annotations, `outputSchema` with a real result shape |
| Security | 30 | Dangerous capabilities (command execution, file deletion/writing, network, credentials, DB mutation), whether they are annotated so clients can gate them, misleading annotations (`readOnlyHint`/`openWorldHint`/`destructiveHint` that contradict the tool's own text), contradictory annotations, instruction-steering language in descriptions (prompt injection, tool poisoning, exfiltration steering), download-and-run instructions (`curl … | sh`), unpinned install instructions (`@latest`), excessive destructive permissions, invisible/bidi characters hiding instructions, credential-shaped schema defaults, unconstrained command/SQL, URL/host (SSRF), and path parameters, credential parameters not marked `format: password` |
| Spec compliance | 15 | Known protocol version, server name/version, sane unique tool names (including names that differ only by case/punctuation), list calls that actually work |

It also estimates the **context cost** of your tool list in tokens — the tax
every agent pays on every request just to see your tools — and reports
**annotation coverage**: how many tools clients can actually gate.
Full rubric with exact points: [`docs/scoring.md`](docs/scoring.md).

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
- **`compare_scores`** — score two tool lists (before/after a change) and
  return the delta per category plus findings added/resolved.
- **`compare_servers`** — audit two live servers (command or endpoint each)
  and compare them side by side, with the leader named.
- **`leaderboard_lookup`** — look a server up in the bundled leaderboard
  snapshot of popular servers audited live, or get the summary (median,
  top/bottom ranks) with no name.

Note that `score_server` starts the command it is given, exactly like the
CLI — only point it at servers you trust enough to run. (For the record:
MCP Score scores itself **100/100, grade A**.)

A [`server.json`](server.json) manifest is included for the official MCP
Registry; registration is pending a settled package name (see the PyPI
note at the top).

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

Inputs: `command` or `url`, `min-score`, `preset` / `fail-on` (gate floors), `badge-path`,
`badge-endpoint-path`, `badge-style`, `comment` (sticky: the same PR comment
is updated in place on every push, not spammed), `baseline-path` + `max-drop`
(regression diff gate), `history-path`, `sarif-path`, `junit-path`.
Outputs: `score`, `grade`. The Markdown report (and diff, with a baseline)
is also written to the job summary. The Action installs MCP Score from its
own checkout, so no PyPI release is needed.
CI recipes — gate, diff, history, Action: [`docs/ci.md`](docs/ci.md);
PR-comment diff workflow:
[`examples/pr-score-diff-workflow.yml`](examples/pr-score-diff-workflow.yml).

## Badge

```bash
mcp-score badge --command "python -m my_server" --output mcp-score-badge.svg
```

Commit the SVG and reference it from your README:

```markdown
![MCP Score](mcp-score-badge.svg)
[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-banderbr-mcp-score-24936d97/badge.svg)](https://www.tensorblock.co/mcp/servers/github-banderbr-mcp-score-24936d97)

```

Regenerate it in CI with the Action's `badge-path` input so it never goes
stale. A badge tells users your server was audited — and what it scored —
before they install it.

Prefer a live-updating badge? Emit the shields.io endpoint JSON instead
and commit that; the badge refreshes whenever CI regenerates the JSON:

```bash
mcp-score badge --command "python -m my_server" --format endpoint \
  --output mcp-score-badge.json
# README: https://img.shields.io/endpoint?url=<url-encoded-json-url>
```

Either badge can also be built from a saved report without re-auditing:
`mcp-score badge --from-report report.json`. Styles match shields.io:
`--style flat|flat-square|plastic|for-the-badge`. Details:
[`docs/badge.md`](docs/badge.md).

## Claim your score

If your server is on the [leaderboard](https://mcp-score.pages.dev/#/leaderboard),
its page (e.g. `https://mcp-score.pages.dev/#/server/<your-server>`) has a
**Claim your score** card with ready-to-paste snippets:

- **README badge** — Markdown for a shields.io badge showing your score and
  grade, linking back to your score page.
- **Embed widget** — an `<iframe>` snippet with your score ring and rank,
  for docs sites and landing pages.

Copy, paste, done — the badge tells users your server was audited before
they install it. Scores are a dated snapshot of the audit, so after you
ship fixes, re-audit locally (`mcp-score check … --fix`), and
[open an issue](https://github.com/banderBR/mcp-score/issues/new?template=add-my-server.yml)
to get the leaderboard refreshed. Prefer a badge that never goes stale?
Generate your own SVG or shields.io endpoint JSON in CI — see
[Badge](#badge) above and [`docs/badge.md`](docs/badge.md).

Not on the leaderboard yet? [Ask to be added](https://github.com/banderBR/mcp-score/issues/new?template=add-my-server.yml)
with your install command or endpoint URL. Servers that cannot be audited
(auth-gated, platform-only, crashing) are listed with their real error —
never given an invented score.

## Scored servers

We audited **128 popular MCP servers live** on 2026-12-31 with the v0.9.0
rules (98 scored; 30 could not be audited — auth-gated remotes, platform
servers, startup crashes — and are listed with their real errors, never
given invented scores). Reproduce it yourself with the entries file in
[`examples/`](examples/):

| Server | Score | Grade |
|---|---:|:---:|
| serena | 96/100 | A |
| browser-mcp | 92/100 | A |
| sequential-thinking (official) | 91/100 | A |
| pinecone | 90/100 | A |
| antv-chart | 89/100 | B |
| huggingface (remote) | 89/100 | B |
| memory (official) | 89/100 | B |
| motherduck | 89/100 | B |
| time (official) | 89/100 | B |
| coingecko | 87/100 | B |
| fetch (official) | 87/100 | B |
| microsoft-learn (remote) | 87/100 | B |

Only **4 of 98** scored servers reach the A band; the median is **72**
(mean 71.3; grades A×4 · B×25 · C×29 · D×29 · F×11). Serena's 96 covers
its pre-activation surface (2 tools listed before a project is
activated). The full table has all 98 — including Playwright (Microsoft)
at 65/D, Chrome DevTools (Google) at 65/D, Firebase (Google) at 64/D,
Firecrawl at 64/D with a ~14k-token tool list, Atlassian at 61/D
(63 tools, ~10k tokens), Microsoft 365 at 59/D with 203 tools costing
~81k tokens of context, Resend at 54/F (145 tools, ~42k tokens), Azure
(Microsoft) at 55/D with 74 tools at ~15.5k tokens, Notion's legacy
local server at 53/F, Redis (official) at 46/F, Bitwarden and Discord
at 46/F, and MySQL at 44/F (0 tools without a reachable database).
Servers that need a credential just to start were audited with
placeholder credentials and are disclosed as such — tools are listed,
never invoked. Auth-gated remotes (Stripe, Linear, Notion, Vercel,
Canva, Asana, PayPal, Postman, Sentry, Cloudflare) returned 401/403
unauthenticated and are shown as failures, not scored.

Score changes vs the 60-server v0.7.0 board are mostly the new v0.9.0
rules (near-duplicate descriptions, enum quality, all-required,
output-schema shape): antv-chart 90→89 (leaving the A band), tavily
81→80, playwright 67→65, azure 57→55, and similar 1–2 point drops.
XcodeBuildMCP dropped 84→72, which is an upstream change in what loads
without Xcode, not just the new rules.

Full table with category breakdowns, context costs, each server's
biggest single win, and notes:
[`examples/LEADERBOARD.md`](examples/LEADERBOARD.md), or the standalone
HTML page [`examples/leaderboard.html`](examples/leaderboard.html). Want your server
scored and listed? [Open an add-my-server issue](https://github.com/banderBR/mcp-score/issues/new?template=add-my-server.yml)
with its install command — or claim the score you already have ([above](#claim-your-score)).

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
# Live audits from an entries file:
#   [{"name": "...", "command": "...", "homepage": "...",
#     "env": {"TOKEN": "placeholder"}, "note": "disclosed in the table"},
#    {"name": "...", "url": "..."}]
mcp-score leaderboard --entries examples/leaderboard-entries.json \
  --output LEADERBOARD.md --html leaderboard.html   # + shareable HTML page
# Audits run in parallel (--jobs, default 4); add --cache-dir .mcp-score-cache
# to reuse reports for 24h (--refresh re-audits everything). The table opens
# with median/mean/grade distribution and each server's biggest single win.

# Or rank saved reports without re-auditing
mcp-score leaderboard --reports-dir examples --output examples/LEADERBOARD.md
```

Servers that fail to answer are listed with their error — never dropped,
never given an invented score. Entry `env` values are passed to the
server process (placeholder credentials for servers that need one just to
start), and `note` is rendered under the table so the audit conditions
stay disclosed. Our own 128-server table is in
[`examples/LEADERBOARD.md`](examples/LEADERBOARD.md).

## Library use

```python
from mcp_score import fetch_server_info, check_server, compare_reports

info = fetch_server_info(command=["python", "-m", "my_server"])
report = check_server(info)
print(report.score, report.grade)
print(report.to_dict())          # JSON-ready
for f in report.findings:
    print(f.severity, f.tool, f.message)

diff = compare_reports(baseline_dict, report.to_dict())
print(diff["scoreDelta"], diff["findingsAdded"])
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

Run the tests with `python -m unittest discover -s tests` (159 tests).

Scored your own server with MCP Score? The most useful thing you can do
for the project is put the [badge](#claim-your-score) in your README and
file a [scoring-calibration issue](https://github.com/banderBR/mcp-score/issues/new?template=scoring_feedback.yml)
for any rule that judged your server unfairly — real servers are how the
rubric gets better.

## License

[MIT](LICENSE)
