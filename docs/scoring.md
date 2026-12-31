# How MCP Score grades a server

MCP Score audits what a server **declares** over the protocol —
`initialize`, `tools/list`, `prompts/list`, `resources/list` — and grades
it out of 100. It never invokes the audited server's tools, and scoring is
deterministic: no LLM judge, no network calls besides the server you point
it at. Same declarations in, same score out.

Grades: **A** ≥ 90 · **B** ≥ 80 · **C** ≥ 70 · **D** ≥ 55 · **F** < 55.

## Documentation — 30 points

| Check | Points |
|---|---:|
| Server instructions in the initialize response | 6 (very short instructions lose 2) |
| Every tool has a description | 12, pro-rated |
| Descriptions are at least 40 chars (what / when / side effects) | 6, pro-rated |
| Parameters are documented | 6, pro-rated |
| Copy-pasted identical descriptions | −1 per extra copy, max −3 |

Info-level (no points): tools without a human-readable `title`,
descriptions over 1500 chars (context tax),
undocumented prompts/resources, tool lists costing over ~8000 tokens of
context per request.

## Schema quality — 25 points

| Check | Points |
|---|---:|
| Parameters are typed (`type`, `enum`, or `$ref`) | 10, pro-rated |
| Parameters carry constraints (`enum`, `minimum`, `pattern`, `format`, `default`, …) | 5, pro-rated |
| Tools carry annotations (`readOnlyHint`, `destructiveHint`, …) | 7, pro-rated |
| Tools declare an `outputSchema` | 3, pro-rated |
| `required` names a parameter that does not exist | −1 each |
| Array parameter without an `items` schema | −0.5 each |
| Duplicate values in an `enum` | −0.5 each |
| Enum values differing only by case (`Fast`/`fast`) | −0.5 each |
| Default/example not matching the declared type | −0.5 each |
| Default not among the `enum` values | −0.5 each |
| Parameter both `required` and carrying a default | −0.5 each |
| Parameter name with spaces/unusual characters | −0.5 each |

Info-level: no `required` list on multi-parameter tools,
`additionalProperties` not set to `false` (hallucinated parameters are
accepted silently).

## Security — 30 points

Starts at 30; deductions for what clients and agents cannot gate:

| Check | Points |
|---|---:|
| Dangerous capability (command execution, file deletion/writing, network, credentials, DB mutation) with no annotations | −2.5 each |
| Same capability, honestly annotated | −0.5 each (clients can gate it) |
| `readOnlyHint` on a tool whose text suggests a dangerous capability | −4 |
| `openWorldHint: false` on a tool whose text suggests network access | −2 |
| `destructiveHint: false` on a tool whose text suggests deletion | −2 |
| Contradictory annotations (`readOnlyHint` + `destructiveHint`) | −2 |
| Instruction-steering language in a description (prompt injection) | −5 |
| Invisible/bidi control characters in name or description | −3 |
| Credential-shaped default/example values in a schema | −3 |
| Unconstrained command/SQL string parameter | −1 |
| Unconstrained URL/host parameter (SSRF surface) | −0.5 |
| Unconstrained path/file/query parameter | −0.5 |
| Credential parameter not marked `format: password` | −0.5 |

The report also prints **annotation coverage** (how many tools carry any
hint, and the readOnly/destructive/openWorld counts), because clients can
only gate what servers declare.

## Spec compliance — 15 points

| Check | Points |
|---|---:|
| Known protocol version reported | 5 (unknown version: 2) |
| Server name reported | 3 |
| Server version reported | 2 |
| Sane, specific tool names | 5, pro-rated |
| Duplicate tool names | −2 |
| Tool names differing only by case/punctuation | −1 |
| Tool names mixing styles (snake_case + camelCase + kebab-case) | −1 |
| A list call (`tools/list`, `prompts/list`, `resources/list`) fails | −1 each |

## Context cost

Every report estimates the token cost of the tool list (~4 chars/token
plus JSON scaffolding). That is the tax every agent pays on every request
just to *see* your tools — often the fastest win is trimming descriptions,
not adding features.

## Disagree with a rule?

Run `mcp-score check --fix` for the ranked list of what to change first.
If a rule genuinely does not apply to your server, ignore its code in
`mcp-score.toml` (see [ci.md](ci.md)) — the points come back, and the
decision is documented in your repo. Still unfair? Open a
scoring-feedback issue with the report; calibration feedback is welcome.

## v0.8.0 security rules

- `security.injection` also covers tool-poisoning/exfiltration steering:
  "send … to https://…", "secretly", fake system/admin authority,
  "override the user", "do not ask permission" (−5).
- `security.remote-code-execution`: download-and-run instructions in a
  description or the server instructions (`curl … | sh`, `irm … | iex`,
  base64 piped to a shell) (−4).
- `security.unpinned-install`: install instructions pinned to nothing
  (`pkg@latest`, `pip install git+https://…` without a ref) (−1).
- `security.excessive-permissions`: more than half of ≥3 tools are
  `destructiveHint` (−2). `security.all-open-world` (info): every one of
  ≥5 tools is `openWorldHint`.

## v0.9.0 rules

- `doc.near-duplicate-description`: tool description pairs with token
  similarity ≥ 0.85 (not identical, but agents still cannot tell them
  apart) (−0.5 per pair, capped at −2).
- `doc.no-parameter-examples` (info): fewer than 20% of ≥5 parameters
  carry an `examples` value.
- Enum quality: `schema.single-value-enum`, `schema.huge-enum` (>50
  values), `schema.mixed-type-enum`, and `schema.boolean-enum` (−0.5
  each); `schema.enum-without-type` (info).
- `schema.all-required`: every one of ≥4 parameters is required (−0.5) —
  agents must invent values for options they do not care about.
- `schema.no-output-schema` (info, points shown): no `outputSchema`, so
  agents guess the result shape. `schema.empty-output-schema` (−0.5):
  an `outputSchema` with no properties describes nothing.
