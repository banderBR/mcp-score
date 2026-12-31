# MCP Score v0.8.0

Audit any MCP server and get a quality and security score out of 100.

## What's new

- **Gate presets and per-category floors** — `check --preset strict|balanced|lenient`
  and `--fail-on security=85` (repeatable), also in `mcp-score.toml`
  (`preset`, `fail-on`) and as GitHub Action inputs (`preset`, `fail-on`).
  A high overall score can no longer hide a weak Security category.
- **`mcp-score compare`** — audit two servers live and print a side-by-side
  report (score, categories, tools, context tokens, errors/warnings).
  `--markdown` for PR comments, `--json` for tooling.
- **Report JSON Schema** — `check --json` carries `schemaVersion: "1"`;
  `mcp-score schema` prints the schema (`docs/report.schema.json`).
- **Remote auth without leaking secrets** — `--bearer-env VAR` and
  `$VAR`/`${VAR}` expansion in `--header` values.
- **New security rules** — tool-poisoning/exfiltration steering,
  download-and-run instructions (`curl … | sh`), unpinned install
  instructions (`@latest`), excessive destructive permissions, and an
  all-open-world info finding.

113 tests, zero dependencies, MIT. MCP Score still scores itself 100/100 (A).

Install from GitHub (PyPI release in progress):

```bash
pip install git+https://github.com/banderBR/mcp-score
mcp-score check --command "npx -y @modelcontextprotocol/server-filesystem /tmp"
```

Full changelog: https://github.com/banderBR/mcp-score/blob/main/CHANGELOG.md
