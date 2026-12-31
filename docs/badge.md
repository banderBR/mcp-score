# Badges

A badge tells users your server was audited — and what it scored — before
they install it. Two flavours:

## Offline SVG (commit the file)

```bash
mcp-score badge --command "python -m my_server" --output mcp-score-badge.svg
```

```markdown
![MCP Score](mcp-score-badge.svg)
```

Regenerate it in CI with the Action's `badge-path` input so it never goes
stale. No external service is involved at render time.

## Live shields.io endpoint (commit the JSON)

```bash
mcp-score badge --command "python -m my_server" \
  --format endpoint --output mcp-score-badge.json
```

This writes the [shields.io endpoint schema](https://shields.io/badges/endpoint-badge):

```json
{"schemaVersion": 1, "label": "MCP Score", "message": "91/100 (A)", "color": "brightgreen"}
```

Commit the JSON (or serve it anywhere) and reference it from your README:

```markdown
![MCP Score](https://img.shields.io/endpoint?url=https%3A%2F%2Fraw.githubusercontent.com%2FOWNER%2FREPO%2Fmain%2Fmcp-score-badge.json)
```

Whenever CI regenerates the JSON (Action input `badge-endpoint-path`),
the badge updates without touching the README.

## Badge from a saved report

No need to audit twice in one pipeline — build either badge from a
`check --json` report you already produced:

```bash
mcp-score check --command "python -m my_server" --json > report.json
mcp-score badge --from-report report.json --format endpoint
```

Colors follow the grade thresholds: brightgreen ≥ 90, green ≥ 80,
yellow ≥ 70, orange ≥ 55, red below.

## Styles

`--style flat|flat-square|plastic|for-the-badge` (shields.io styles) works
for both the offline SVG and the endpoint JSON, and as the Action's
`badge-style` input.
