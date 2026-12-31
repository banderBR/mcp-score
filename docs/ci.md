# MCP Score in CI

Four ways to keep a server's score honest, from lightest to strictest.
All of them work with the GitHub Action or the plain CLI.

## 1. Score gate (`--min-score`)

Fail the build when the score drops below a floor:

```bash
mcp-score check --command "python -m my_server" --min-score 80
# exit code 2 below 80
```

Or set it once in `mcp-score.toml` next to your server:

```toml
min-score = 80
ignore = ["doc.undocumented-parameter"]  # rules you consciously accepted
```

Ignored findings are suppressed and their points added back (capped at
the category maximum), so the config file documents the decision.

## 2. Regression diff (`mcp-score diff`)

A floor does not catch a slide from 94 to 85. Commit a baseline report
and diff every audit against it:

```bash
# once, and after every intentional improvement:
mcp-score check --command "python -m my_server" --json > mcp-score-baseline.json

# in CI: audit live and compare, fail on any drop
mcp-score diff mcp-score-baseline.json --command "python -m my_server" --max-drop 0

# or compare two saved reports; --markdown for a PR comment, --json for tooling
mcp-score diff before.json after.json --markdown
```

The diff shows the score delta, per-category deltas, tool/context-cost
changes, and findings added vs resolved — so a PR that quietly removes
annotations or descriptions is visible in review. A copy-ready workflow
is in [`examples/pr-score-diff-workflow.yml`](../examples/pr-score-diff-workflow.yml).

## 3. History (`--history`)

Append every audit to a JSON file and watch the trend:

```bash
mcp-score check --command "python -m my_server" --history scores.json
# history: my-server 85 → 91/100 (▲ +6 since 2026-12-01, run #4)

mcp-score history scores.json   # sparkline + dated runs per server
```

Commit `scores.json` and release notes can cite real, dated measurements.

## 4. GitHub Action

```yaml
- uses: banderBR/mcp-score@v1
  with:
    command: "node dist/index.js"
    min-score: "80"
    comment: "true"                 # sticky PR comment, updated in place
    baseline-path: "mcp-score-baseline.json"  # optional: regression diff
    max-drop: "0"                   # fail if the score drops at all
    badge-path: "mcp-score-badge.svg"         # optional: regenerate SVG badge
    badge-endpoint-path: "mcp-score-badge.json"  # optional: shields endpoint JSON
```

Inputs: `command` or `url`, `min-score`, `preset` / `fail-on`, `comment`
(sticky: identified by a `<!-- mcp-score -->` marker and updated in place
on every push instead of spamming new comments), `baseline-path`,
`max-drop`, `badge-path`, `badge-endpoint-path`, `badge-style`,
`history-path`, `sarif-path`, `junit-path`.
Outputs: `score`, `grade`. The Markdown report (and the diff, when a
baseline is given) is written to the job summary. The Action installs
MCP Score from its own checkout, so it works with or without PyPI.

A full copy-ready workflow: [`examples/github-action-workflow.yml`](../examples/github-action-workflow.yml).

## 5. Code scanning + test reporters (SARIF / JUnit)

Emit the findings where your CI already looks:

```bash
# GitHub code scanning: findings appear in the Security tab, tracked by rule
mcp-score check --command "python -m my_server" --sarif mcp-score.sarif
# upload with github/codeql-action/upload-sarif in your workflow

# JUnit XML for Jenkins/GitLab/Azure test reporters:
# error findings fail, warnings are skipped, plus a score-gate test case
mcp-score check --command "python -m my_server" --junit mcp-score-junit.xml --min-score 80
```

Both combine with `--json` (stdout stays pure JSON; file notices go to
stderr). SARIF results point at a synthetic `<server>.mcp.json` artifact
with the tool name in `logicalLocations`, since findings describe a
running server's declarations rather than a source file.

## 6. Scaffold it all (`mcp-score init`)

```bash
cd your-server-repo
mcp-score init --command "node dist/index.js" --min-score 80
# created mcp-score.toml
# created .github/workflows/mcp-score.yml
# + prints the README badge snippet
```

Existing files are never overwritten without `--force`.

## Local loop (`--watch`)

While fixing findings, re-score on every save:

```bash
mcp-score check --command "python -m my_server" --watch
mcp-score check --command "node dist/index.js" --watch --watch-path src --fix
```

Watch polls file mtimes (default: current directory, skipping
`.git`/`node_modules`/venvs) and re-audits after each change; Ctrl-C stops.

## Gate presets and per-category floors (v0.8.0)

An overall minimum can hide a weak category. Use a preset, individual
floors, or both (CLI overrides preset overrides `mcp-score.toml`):

```bash
mcp-score check --command "python -m my_server" --preset strict
mcp-score check --command "python -m my_server" --fail-on security=85
```

| Preset | Overall | Category floors |
|---|---:|---|
| `strict` | 90 | Security ≥ 90%, Documentation/Schema ≥ 80%, Spec ≥ 90% |
| `balanced` | 80 | Security ≥ 80% |
| `lenient` | 60 | — |

In `mcp-score.toml`: `preset = "balanced"` and
`fail-on = ["security=85", "documentation=70"]`. In the GitHub Action:
`preset:` and `fail-on: "security=85,documentation=70"` inputs.
Gate failures exit with code 2 and name the failing floor.
