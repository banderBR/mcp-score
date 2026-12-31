# MCP Score v0.9.0

Audit any MCP server and get a quality and security score out of 100.

## Headline: 128 servers audited live

The leaderboard more than doubles, from 60 to **128 popular MCP servers
audited live** (98 scored; 30 listed as failures with their real errors —
auth-gated remotes, platform-only servers, startup crashes). Median
**72**, mean 71.3, grades A×4 · B×25 · C×29 · D×29 · F×11. Only **4 of
98** reach the A band: serena 96 (pre-activation surface), browser-mcp
92, sequential-thinking 91, pinecone 90. Re-auditing the original 60
under the new rules moved 12 scores, mostly −1/−2 (antv-chart 90→89
leaves the A band).

Full table: https://github.com/banderBR/mcp-score/blob/main/examples/LEADERBOARD.md

## What's new

- **Parallel, cached leaderboard audits** — `--jobs` (default 4),
  `--cache-dir` / `--cache-ttl-hours` / `--refresh` (credential values are
  never written to the cache). The table opens with median/mean/grade
  distribution and each server's biggest single win; the HTML page gains
  stat cards, findings counts, and a top-fix column.
- **HTML report redesign** — grade ring, stat chips (tools, context cost,
  annotation coverage), category bars, findings grouped by severity,
  ranked fixes, light/dark. Still one self-contained file, no scripts.
  Sample: `examples/sample-report.html`.
- **New checks** — near-duplicate tool descriptions, parameter-example
  coverage, enum quality (single-value / huge / mixed-type / boolean /
  untyped enums), all-parameters-required, and output-schema
  presence/shape.
- **Two new MCP-server tools** — `compare_servers` (audit two live
  servers side by side) and `leaderboard_lookup` (rank/score lookup in
  the bundled 128-server snapshot, or the median/top/bottom summary).
- **Badge styles** — `--style flat|flat-square|plastic|for-the-badge`,
  plus the Action's `badge-style` input.
- **Sticky PR comments** — the Action's `comment` input updates the same
  MCP Score comment in place on every push instead of spamming new ones.
- Remote audits identify as `mcp-score/<version>`; some endpoints were
  403-ing the default urllib user agent as bot traffic.

131 tests, zero dependencies, MIT. MCP Score scores itself 100/100 (A)
with zero findings.

Install from GitHub (PyPI release in progress):

```bash
pip install git+https://github.com/banderBR/mcp-score
mcp-score check --command "npx -y @modelcontextprotocol/server-filesystem /tmp"
```

Full changelog: https://github.com/banderBR/mcp-score/blob/main/CHANGELOG.md
