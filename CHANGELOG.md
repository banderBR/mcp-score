# Changelog

## 0.10.0 — Unreleased

- **Endpoint discovery**: `--url` accepts either the site link or the
  direct MCP endpoint — we find it either way. If initialize fails at
  the pasted URL, discovery tries hinted endpoints (page links/meta/
  JSON-LD, `/.well-known/mcp.json`, `/llms.txt`) and the common paths
  (`/mcp`, `/sse`, `/mcp/sse`, `/api/mcp`, `/v1/mcp`,
  `/.well-known/mcp`, plus `/mcp` beside stripped parent paths), same
  origin only so auth headers never leak. A direct endpoint demanding
  auth stops discovery with a clear message; total failure lists every
  endpoint tried. Progress prints to stderr; the report shows the
  endpoint that answered. Truncated/reset HTTP responses are retried
  (our calls are read-only).

- **`mcp-score plan`**: the web fix simulator comes to the CLI. Findings
  become a prioritized **Now / Next / Later** checklist (Now = errors,
  `security.*` codes, or fixes worth >= 2 points; Next = other scored
  fixes; Later = 0-point polish), each item with recoverable points, an
  effort estimate (documented per-rule heuristic, capped per item), a
  drafted example fix using the real tool/parameter names — description
  templates, annotation values inferred from danger/read/network words,
  parameter patches — and a copy-paste JSON tool patch where one applies.
  Every group shows the cumulative projected score (capped at 100).
  Same target flags as `check` (`--command`/`--url`/`--header`/
  `--timeout`/`--env`/`--bearer-env`, plus `--config` ignore rules),
  `--json` for tooling, `--markdown` for issues/PRs, and
  `--from-report PATH` to plan from a saved `check --json` report.
  Python API: `build_plan(report_or_dict, tools=None)`.
- Reports now carry a sanitized tools snapshot on the `Report` object
  (name/title/description, parameter name/type/description, required,
  hint annotations — never defaults/examples) so plan examples are
  concrete. It is deliberately **not** in `check --json` output:
  `schemaVersion` stays `"1"` and shared reports don't leak full tool
  descriptions; `--from-report` plans draft from finding names instead.
- 159 tests (26 new), still zero dependencies.

## 0.9.0 — Unreleased

- **Bigger leaderboard**: the leaderboard grows from 60 to **128 popular MCP servers audited
  live** (98 scored, 30 listed as failures with real errors — auth-gated
  remotes, platform-only servers, startup crashes). Median 72, mean 71.3,
  grades A×4 · B×25 · C×29 · D×29 · F×11; only 4 of 98 reach the A band
  (serena 96 on its pre-activation surface, browser-mcp 92,
  sequential-thinking 91, pinecone 90). Re-auditing the original 60 under
  the new rules moved 12 scores, mostly −1/−2 (antv-chart 90→89 leaves
  the A band; xcodebuild 84→72 is an upstream change).
- Leaderboard audits run in parallel (`--jobs`, default 4) with an optional
  report cache (`--cache-dir`, `--cache-ttl-hours`, `--refresh`; credential
  values are never written to the cache). The table now opens with
  median/mean/grade-distribution stats and lists each server's biggest
  single win; the HTML page gains stat cards, findings counts, and a
  top-fix column.
- HTML report redesign: grade ring, stat chips (tools, context cost,
  annotation coverage), category bars with percentages, findings grouped
  by severity with counts and rule codes, ranked fixes, light/dark via
  `prefers-color-scheme`. Still one self-contained file, no scripts.
  Sample: `examples/sample-report.html` (official filesystem server).
- New checks: near-duplicate tool descriptions
  (`doc.near-duplicate-description`), parameter-example coverage
  (`doc.no-parameter-examples`, info), enum quality
  (`schema.single-value-enum`, `schema.huge-enum`, `schema.mixed-type-enum`,
  `schema.boolean-enum`, `schema.enum-without-type`),
  `schema.all-required`, and output-schema presence/shape
  (`schema.no-output-schema`, `schema.empty-output-schema`).
- MCP-server mode gains two tools: `compare_servers` (audit two live
  servers side by side) and `leaderboard_lookup` (bundled leaderboard
  snapshot: rank/score lookup or median/top/bottom summary).
- Badge styles: `--style flat|flat-square|plastic|for-the-badge` for the
  SVG and shields endpoint badges, plus the Action's `badge-style` input.
- Sticky PR comments: the Action's `comment` input now updates the same
  MCP Score comment in place (identified by a `<!-- mcp-score -->` marker
  in the Markdown report/diff) instead of posting a new one per push.
- 131 tests (18 new), still zero dependencies. MCP Score scores itself
  100/100 (A) with zero findings.

## 0.8.0 — 2026-12-31

- Gate presets and per-category floors: `check --preset strict|balanced|lenient`
  bundles an overall minimum with category floors (strict = 90 overall,
  Security ≥ 90%, Documentation/Schema ≥ 80%, Spec ≥ 90%; balanced = 80 +
  Security ≥ 80%; lenient = 60). `--fail-on security=85` (repeatable;
  documentation/schema/security/spec) sets floors individually, so a high
  overall score can no longer hide a weak Security category. Config gains
  `preset = "…"` and `fail-on = ["security=85"]`; CLI overrides preset
  overrides config. The GitHub Action gains `preset` / `fail-on` inputs.
- `mcp-score compare`: audit two servers live (`--command-a/--url-a` vs
  `--command-b/--url-b`, per-side headers/bearer env/labels) and print a
  side-by-side report — score, categories, tools, context tokens,
  errors/warnings, and who leads. `--markdown` for PR comments/docs,
  `--json` for tooling.
- Report JSON Schema: `check --json` now carries `schemaVersion: "1"`;
  `mcp-score schema` prints the schema and `docs/report.schema.json` ships
  it, so CI consumers can validate reports and pin to a version.
- Remote auth without leaking secrets: `--bearer-env VAR` sends
  `Authorization: Bearer <token>` from an environment variable, and
  `--header` values expand `$VAR`/`${VAR}` (missing variables are a clear
  error, never a silent empty header).
- New security rules: tool-poisoning/exfiltration steering in descriptions
  ("send … to https://…", "secretly", fake system/admin authority,
  "override the user", "do not ask permission" — `security.injection`),
  download-and-run instructions in descriptions or server instructions
  (`curl … | sh`, `irm … | iex`, base64-to-shell —
  `security.remote-code-execution`, −4), unpinned install instructions
  (`@latest`, unref'd `git+https://` — `security.unpinned-install`, −1),
  excessive destructive permissions (most tools `destructiveHint` —
  `security.excessive-permissions`, −2), and an info finding when every
  tool is `openWorldHint`. MCP Score still scores itself 100/100 (A).
- 113 tests (21 new), still zero dependencies.

## 0.7.0 — 2026-12-30

- `mcp-score init`: scaffold `mcp-score.toml` + `.github/workflows/mcp-score.yml`
  in a server repo and print the README badge snippet. Existing files are
  never overwritten without `--force`.
- CI-native reports: `check --sarif PATH` (SARIF 2.1.0 for GitHub code
  scanning, one rule per finding code) and `check --junit PATH` (JUnit XML
  for test reporters; error findings fail, warnings are skipped, plus a
  score-gate test case). Both combine with `--json` without polluting
  stdout. The GitHub Action gains `sarif-path` / `junit-path` inputs.
- `check --watch`: re-score whenever watched files change (mtime polling,
  `--watch-path` repeatable, `--watch-interval`), for the fix-and-recheck
  loop. Ctrl-C stops.
- New checker rules: default/example values that do not match the declared
  type, defaults outside their enum, parameters both `required` and
  carrying a default, enum values differing only by case, parameter names
  with spaces/unusual characters (all −0.5, schema), tool names mixing
  snake_case/camelCase/kebab-case (−1, spec), and an info finding for
  tools without a human-readable `title`. MCP Score still scores itself
  100/100 (A).
- Leaderboard HTML: `leaderboard --html PATH` writes a standalone,
  shareable leaderboard page (inline CSS, dark-mode aware, no scripts);
  `examples/leaderboard.html` is generated from the live table.
- Leaderboard expanded from 39 to 60 servers audited live on 2026-12-30
  (56 scored, median 72.5, still only 2 in the A band): MotherDuck 89/B,
  Perplexity 85/B, Postgres (Crystal DBA) and XcodeBuildMCP 84/B,
  Elasticsearch 82/B, Qdrant 80/B; Azure (Microsoft) 57/D with 74 tools
  costing ~15.5k context tokens, Atlassian 61/D (63 tools), Firebase
  64/D, Shopify Dev 60/D, Playwright (ExecuteAutomation) 47/F. Neon
  (placeholder credential rejected) and the archived Sentry server
  (startup crash) join Brave Search and Chroma as disclosed failures.
  A few earlier scores moved under the new rules (Playwright 69 → 67,
  Supabase 73 → 71, YouTube Transcript 81 → 80).

## 0.6.0 — 2026-12-30

- `mcp-score diff`: compare two scores — two saved `check --json` reports,
  or a committed baseline vs a live audit — with per-category deltas,
  tool/context-cost changes, and findings added/resolved. `--max-drop`
  turns it into a CI regression gate (exit 2), `--markdown` makes a PR
  comment, `--json` feeds tooling. Copy-ready workflow in
  `examples/pr-score-diff-workflow.yml`; the GitHub Action gains
  `baseline-path`/`max-drop` inputs.
- Score history: `check --history scores.json` appends each audit and
  prints the trend vs the previous run; `mcp-score history scores.json`
  shows a sparkline and dated runs per server. Action input
  `history-path`.
- Live badge: `badge --format endpoint` emits the shields.io endpoint
  JSON schema, so the README badge updates whenever CI regenerates the
  JSON. `badge --from-report report.json` builds either badge from a
  saved report without re-auditing. Action input `badge-endpoint-path`.
- New security checks: misleading `openWorldHint: false` /
  `destructiveHint: false` annotations, unconstrained command/SQL string
  parameters (warning), unconstrained URL/host parameters (SSRF surface),
  credential parameters not marked `format: password`, annotation
  coverage stats in every report, undocumented prompts/resources, and a
  context-cost warning past ~8000 tokens. Parameter-name matching is
  word-based, so `page_token` is not mistaken for a credential.
- MCP-server mode gains a third tool, `compare_scores` (before/after tool
  lists → deltas), alongside `score_server` and `score_tools`. MCP Score
  still scores itself 100/100 (A).
- `check --env KEY=VALUE` (repeatable) and leaderboard entries `env` /
  `note` fields, so servers that need placeholder credentials to start
  can be audited and disclosed as such.
- Docs: `docs/scoring.md` (exact rubric), `docs/ci.md` (gate/diff/
  history/Action recipes), `docs/badge.md` (SVG + live endpoint).
- Leaderboard expanded from 14 to 39 servers audited live on 2026-12-30
  (37 scored): AntV Chart joins sequential-thinking in the A band
  (90 vs 91), DBHub 86/B, Exa and Figma Context 84/B, Wikipedia 87/B;
  Playwright 69/D, Chrome DevTools 65/D, Desktop Commander 58/D,
  Kubernetes 57/D, Notion (legacy local) 53/F, Redis 47/F, MySQL 44/F
  (0 tools listed without a database). Brave Search (needs API key) and
  Chroma (startup crash) are listed as failures with their real errors.
  Placeholder-credential audits are disclosed in the table notes.
  Scores for previously listed servers moved slightly under the new
  security rules (e.g. everything 74 → 69, git 73 → 71).

## 0.5.0 — 2026-12-30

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
