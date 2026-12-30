# Changelog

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
