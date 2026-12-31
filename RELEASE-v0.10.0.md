# MCP Score v0.10.0

Audit any MCP server and get a quality and security score out of 100 —
and now, a plan for fixing it.

## Headline: `mcp-score plan`

The web fix simulator comes to the CLI. `check --fix` told you which
fixes were worth the most points; `plan` turns the findings into a
prioritized checklist you can work through:

```bash
mcp-score plan --command "python -m my_server"
mcp-score plan --url https://example.com/mcp --markdown   # for issues/PRs
mcp-score plan --from-report baseline.json                # from a saved check --json
```

- **Now / Next / Later grouping** — Now is anything error-severity, any
  `security.*` finding, or a fix worth ≥ 2 points; Next is the remaining
  scored fixes; Later is 0-point polish (titles, parameter examples,
  context cost).
- **Effort estimates** per item (a documented per-rule heuristic: ~1 min
  for a title, ~5 for a tool description, ~15 to scrub injection text,
  capped per item so huge tool lists stay sane).
- **Projected score after each group**, cumulative and capped at 100 —
  see what "just do the Now list" buys you.
- **Drafted example fixes** using your real tool and parameter names:
  description templates (what / when / inputs / side effects),
  annotation values inferred from danger/read/network words in the tool
  text (a `delete_file` draft gets `destructiveHint: true`, never
  `readOnlyHint`), parameter description/type/constraint patches, and a
  **copy-paste JSON tool patch** wherever one applies.
- Same target flags as `check` (`--command` / `--url` / `--header` /
  `--timeout` / `--env` / `--bearer-env`, `--config` ignore rules),
  `--json` for tooling, `--markdown` checklist for issues and PRs.
- Python API: `from mcp_score import build_plan`.

Under the hood, live reports now carry a sanitized tools snapshot
(name/title/description, parameter name/type/description, required, hint
annotations — never defaults or examples, which can hold secrets) so the
drafted examples are concrete. The snapshot is deliberately **not** in
`check --json` output: `schemaVersion` stays `"1"`, and reports you share
don't leak full tool descriptions. Plans built `--from-report` draft
from the tool/parameter names in the findings instead.

151 tests (18 new), zero dependencies, MIT. MCP Score scores itself
100/100 (A) with zero findings.

Install from GitHub (PyPI release in progress):

```bash
pip install git+https://github.com/banderBR/mcp-score
mcp-score plan --command "npx -y @modelcontextprotocol/server-filesystem /tmp"
```

Full changelog: https://github.com/banderBR/mcp-score/blob/main/CHANGELOG.md
