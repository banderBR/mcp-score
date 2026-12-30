# Changelog

## 0.5.0 — Unreleased

- `mcp-score check --fix`: ranked list of fixes, most points first, so
  server authors know exactly what to change to raise their score.
  Findings now carry a stable rule `code`, approximate `points` cost, and
  an actionable `fix`; JSON output includes grouped `suggestions`, and
  Markdown/HTML reports get a "How to raise the score" section.
- Config file `mcp-score.toml` (auto-discovered, or `--config PATH`):
  `min-score` CI gate and `ignore = ["rule.code", ...]` to suppress
  findings you have consciously accepted, with their points added back.
- Leaderboard expanded to 14 servers audited live on 2026-12-30: added
  Context7 (73/C), Playwright (69/D), Chrome DevTools (66/D), Puppeteer
  (73/C), Postgres (66/D), and GitHub (46/F). Brave Search is listed as
  not auditable without an API key — failures are shown, never invented.

## 0.4.0 — 2026-12-30

- `mcp-score check --html report.html`: standalone HTML report page —
  inline CSS, no scripts, no external assets, all server-supplied text
  escaped. Made to be shared, emailed, or committed as-is.
- Real leaderboard: audited 7 official MCP servers live on 2026-12-30
  (sequential-thinking 91/A down to git 73/C). Results in
  `examples/LEADERBOARD.md`, entries in `examples/leaderboard-entries.json`
  so anyone can reproduce them.

## 0.3.0 — 2026-12-30

- `server.json` manifest for the official MCP Registry
  (`io.github.banderBR/mcp-score`, PyPI package, `serve` argument), plus the
  `mcp-name` ownership marker in the README. Registration follows the PyPI
  release.
- GitHub Action now installs MCP Score from its own checkout instead of
  PyPI, so `banderBR/mcp-score@v1` works before/without the PyPI release.
  Copy-ready workflow in `examples/github-action-workflow.yml`.
- New checker rules: copy-pasted tool descriptions, bloated descriptions
  (context cost), array parameters without an `items` schema, and duplicate
  enum values.
- README rewritten around a one-command quickstart that works today
  (install from GitHub), with a comparison table and FAQ. No unverified
  claims.
- Project hygiene: `CONTRIBUTING.md`, `SECURITY.md`, issue/PR templates,
  and a pre-commit hook definition.

## 0.2.0 — 2026-12-30

- `mcp-score serve`: MCP Score is now itself an MCP server over stdio, exposing
  `score_server` (audit by command/URL) and `score_tools` (audit a raw tool
  list) with structured results. Zero dependencies, like the rest.
- `mcp-score leaderboard`: score many servers from an entries file (or rank
  saved `--json` reports) and render a ranked Markdown table; failures are
  listed with their errors.
- New checker rules: contradictory annotations (`readOnlyHint` +
  `destructiveHint`), invisible/bidi characters in tool names/descriptions,
  credential-shaped schema defaults/examples, `required` entries that name
  unknown parameters, confusable tool names (differing only by
  case/punctuation), and `additionalProperties: false` guidance.
  `minItems`/`maxItems` now count as schema constraints.
- Example leaderboard entries and generated table in `examples/`.

## 0.1.0 — 2026-12-30

- Initial release.
- `mcp-score check` for stdio and Streamable HTTP servers: score out of 100 across
  Documentation, Schema quality, Security, and Spec compliance.
- Security checks: dangerous capabilities, misleading `readOnlyHint`,
  instruction-steering language in tool descriptions, unconstrained path/command
  parameters.
- Context-cost estimate for the tool list.
- `--json`, `--markdown`, `--verbose`, and `--min-score` CI gate.
- `mcp-score badge` generates an offline SVG badge.
- Composite GitHub Action with score outputs, job summary, and PR comments.
