# Changelog

## 0.2.0 — Unreleased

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
