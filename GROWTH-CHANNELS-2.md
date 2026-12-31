# MCP Score — distribution mechanics beyond directories

Researched 2027-01-01 (Asia/Riyadh). Constraints applied throughout: free only,
no personal-voice promotion (no posts/articles/maker comments in Bandar's voice),
no paid placement, no fake engagement. No submissions or sign-ins were made.

Local state checked: `server.json` exists (`io.github.banderBR/mcp-score`,
v0.10.0, schema 2025-12-11) but its only package is PyPI `mcp-score`, which is
not publishable by us (see §2). README line 1 already carries the registry
ownership marker `<!-- mcp-name: io.github.banderBR/mcp-score -->`.
`action.yml` is at repo root with branding (shield/green). README already
advertises `uses: banderBR/mcp-score@v1` — so the `v1` tag must exist or that
snippet is broken for anyone who copies it. The Pages site
(`mcp-score.pages.dev`, static files in `~/workspace/mcp-score-web/`) has no
`/mcp` endpoint; it is a website, not a remote MCP server.

## Ranked next steps (impact / effort)

| # | Move | Impact | Effort | Blocker |
|---|------|--------|--------|---------|
| 1 | Publish PyPI as **`mcp-score-cli`** via Trusted Publisher, add same-named console script, update `server.json` identifier, then `mcp-publisher publish` | High — unlocks `pip install`/`uvx` *and* the official registry in one chain | ~1–2 h incl. workflow | PyPI account + 2FA; pending publisher does **not** reserve the name, so publish promptly |
| 2 | GitHub release `v0.10.0` + floating `v1` tag + Marketplace checkbox (Security primary, Code quality secondary) | High — README already promises `@v1`; Marketplace is searchable install intent | ~30 min | Marketplace Developer Agreement + 2FA in web UI only (not API/CLI) |
| 3 | Repo topics (≤20) + About description/website + social preview | Medium — feeds GitHub topic pages and every scraper that keys on topics | ~15 min | None |
| 4 | OCI image on GHCR as second registry package | Medium — registry entry that needs no PyPI/npm name at all; also Glama-friendly Dockerfile | ~1 h | GHCR package must be flipped to Public after first push |
| 5 | LibHunt submit (repo URL only, no account) | Low–medium, permanent listing | ~5 min | None apparent |
| 6 | npm wrapper `mcp-score-cli` (or scoped) with `mcpName` | Medium — `npx` door + second registry package | Half day (shim must find Python/uv) | npm account + 2FA; first publish is manual, trusted publishing only after package exists |
| 7 | Hosted remote MCP endpoint (Cloudflare Worker `/mcp`) → `remotes` entry | Medium–high long term, zero-install for agents | Half day+ (port score_tools/leaderboard; score_server-by-command cannot run remotely) | Must be a real, functioning streamable-http endpoint — homepage URL in `remotes` = non-functioning listing, removable |
| 8 | OpenSSF Scorecard action + badge; Best Practices badge later | Low (trust signal, not discovery) | ~30 min / questionnaire | Score may look weak at 1 star (branch protection, code review checks) — check before displaying |
| 9 | AlternativeTo / OpenSourceAlternative.to / SaaSHub | Low, slow queues | ~20 min each | See §5: eligibility/queue problems; SaaSHub rejects free subdomains (`*.pages.dev`) |
| — | Product Hunt, awesome-badges, shields.io service badge, GitHub Collections self-submit, OSSInsight | Skip for now | — | Personal voice required (PH), maturity gates (badges), no self-submit path (Collections), OSSInsight shut down 2026-12-04 per search result |

---

## 1. Official MCP Registry — exact path

Registry is still **preview** (breaking changes/data resets possible), stores
metadata only, versions are immutable and must be unique per publish, and
publishing is via the `mcp-publisher` CLI — not a PR. Namespace is decided by
auth: `mcp-publisher login github` (device flow) grants
`io.github.banderBR/*`, which matches the existing `server.json` name exactly.
Org-namespace limitation does not apply (personal account).
Sources: https://github.com/modelcontextprotocol/registry/blob/main/docs/modelcontextprotocol-io/authentication.mdx ·
https://mcplisted.com/blog/publish-official-mcp-registry/ ·
https://agentsindex.org/guides/publish-mcp-server-to-official-registry/

Current requirements (official requirements doc): each version needs at least
one of `packages`, `remotes`, or an HTTPS `websiteUrl` (setup instructions for
embedded/manual servers); packages only from trusted public registries
(npmjs, PyPI, NuGet, crates.io, Docker Hub/GHCR/Quay/GAR/ACR/MCR, MCPB from
GitHub/GitLab releases); description ≤100 chars (ours is 76 — OK);
≤128 KiB total.
Source: https://raw.githubusercontent.com/modelcontextprotocol/registry/refs/heads/main/docs/reference/server-json/official-registry-requirements.md

### Options, in order of preference

**A. PyPI package (recommended, §2).** Change `server.json` package identifier
`mcp-score` → `mcp-score-cli`, keep `registryType: pypi`,
`registryBaseUrl: https://pypi.org`, `runtimeHint: uvx`,
`packageArguments: [{type: positional, value: serve}]`, version `0.10.0`.
Ownership proof = `mcp-name: io.github.banderBR/mcp-score` in the PyPI README
— already present as an HTML comment in README.md, which becomes the PyPI
long description. Critical detail: `uvx mcp-score-cli serve` runs the
executable named `mcp-score-cli`, so `pyproject.toml` must add
`mcp-score-cli = "mcp_score.cli:main"` alongside the existing `mcp-score`
script (keep both; `pip install mcp-score-cli` then provides `mcp-score` too).

**B. OCI/GHCR package (no name fight at all).** Add a `Dockerfile`
(`python:3.12-slim`, copy `src/`, `ENTRYPOINT ["python","-m","mcp_score"]`
or installed `mcp-score`, non-root user) with
`LABEL io.modelcontextprotocol.server.name="io.github.banderBR/mcp-score"`.
Publish via GitHub Actions (`packages: write`) to
`ghcr.io/banderbr/mcp-score:0.10.0` (GHCR names are lowercase), flip the
package to **Public** once, then add to `server.json`:
`{"registryType":"oci","identifier":"ghcr.io/banderbr/mcp-score:0.10.0","transport":{"type":"stdio"},"packageArguments":[{"type":"positional","value":"serve"}]}`
(identifier must include registry + tag; label must match `name` exactly).
Can coexist with the PyPI package in the same `server.json`.
Sources: https://connector.zone/guides/publishing-your-mcp-server-as-a-container-image/ ·
http://dev.to/danielneuron/how-to-publish-any-local-cli-to-the-official-mcp-registry-via-github-actions-oidc-zero-npm-token-21jb

**C. npm package (§2).** `registryType: npm`, identifier `mcp-score-cli`
(or scoped), ownership proof = `"mcpName": "io.github.banderBR/mcp-score"` in
`package.json`. Only `registry.npmjs.org` accepted.

**D. Remote entry — not valid today.** `remotes: [{type: streamable-http, url}]`
requires a publicly accessible, functioning MCP endpoint. `mcp-score.pages.dev`
is a static site with no `/mcp`; listing it would be a non-functioning server
(removable under moderation policy) and useless to clients. It becomes valid
only after shipping a real hosted endpoint (e.g. Cloudflare Worker implementing
initialize/tools-list/tools-call for `score_tools`, `compare_scores`,
`leaderboard_lookup`, and URL-based `score_server`; stdio-command auditing
cannot run there). Note the registry verifies namespace control, not URL
control — that is not a licence to list a dead endpoint.
Sources: https://mcpshipyard.com/guides/publish-to-the-official-mcp-registry ·
https://xmcp.dev/ai/docs/discoverability/registries

**E. websiteUrl-only entry — technically allowed, weak.** Since registry
v1.8.23 (2026-12-06), omitting both arrays is allowed if an HTTPS `websiteUrl`
points to setup instructions. Ours could point at the GitHub README's
MCP-server-mode section. This gets a listing with no installable package —
clients/sub-registries that key on packages will skip it, and it burns version
`0.10.0` (immutable) on a weak entry. Only use as a stopgap with a throwaway
version (e.g. `0.10.0` → publish website-only as `0.10.1` later with packages),
and prefer A/B which are both cheap.
Source: https://jsonvue.com/en/blog/articles/mcp-registry-install-option-json-2026.html

### Publish sequence (once A or B exists)

```bash
brew install mcp-publisher        # or binary from modelcontextprotocol/registry releases
mcp-publisher validate            # check server.json locally first
mcp-publisher login github        # device flow; grants io.github.banderBR/*
mcp-publisher publish             # reads ./server.json
# verify: GET https://registry.modelcontextprotocol.io/v0.1/servers?search=io.github.banderBR/mcp-score
```

For repeatable releases, GitHub Actions OIDC (`mcp-publisher login github-oidc`,
`id-token: write`) removes stored secrets. Every subsequent registry publish
needs a **new unique version** in `server.json` — bump it with each release.
Blocker today: none of A–D artifacts exist yet; the current `server.json`
points at a PyPI name we cannot publish (§2), so publishing it as-is would fail
package-ownership validation.

## 2. Package names — checked 2027-01-01

Method: fetched `https://pypi.org/pypi/<name>/json` and
`https://registry.npmjs.org/<name>`; HTTP 404 = no such project/package.
**404 is not a guarantee**: both registries refuse names that collide after
removing punctuation (PyPI "ultranormalize": drop `. _ -`, read `l/i` as `1`,
`o` as `0`; npm similar "too similar" 403), plus reserved/prohibited lists.
Sources: https://www.domhaul.com/package-name-checker/pypi ·
https://pypi.org/project/dist-precheck/ ·
https://www.domhaul.com/package-name-checker/npm

| Name | PyPI | npm | Verdict |
|------|------|-----|---------|
| `mcp-score` | 404 (no project) | 404 | **Do not use.** Ultranormalizes to `mcpscore`, which exists on PyPI (competitor, `pip install mcpscore`) — PyPI will refuse as too similar; npm unscoped likely 403 too-similar for the same reason. This, not an existing `mcp-score` project, is almost certainly the real blocker. |
| `mcp-score-cli` | 404 | 404 | **Recommended.** Ultranormalized `mcpscorecli` collides with nothing found. Reads clearly, keeps brand + command name. |
| `mcpscore-cli` | 404 | 404 | Available-looking but worse: visually merges with competitor `mcpscore`; confusion/typosquat optics. Avoid. |
| `mcp-score-audit` | 404 | not checked | Fallback if `mcp-score-cli` is refused. |
| `mcp-quality-score` | 404 | not checked | Second fallback; weaker brand match. |
| `@banderbr/mcp-score` (npm scoped) | n/a | scope-dependent | Scoped names bypass similarity rules; needs an npm account whose username/org is `banderbr` (unverified). Good npm option if the scope is obtainable: `npx @banderbr/mcp-score`. |

### PyPI Trusted Publisher steps (for `mcp-score-cli`)

1. PyPI account with 2FA (mandatory for publishing).
2. At https://pypi.org/manage/account/publishing/ create a **pending publisher**:
   project name `mcp-score-cli`, owner `banderBR`, repository `mcp-score`,
   workflow filename (e.g. `publish.yml`), environment `pypi`.
   **A pending publisher does not create or reserve the name** — if someone
   registers it first, the pending publisher is invalidated. Publish soon
   after configuring.
3. Rename in `pyproject.toml`: `name = "mcp-score-cli"`, add second script
   `mcp-score-cli = "mcp_score.cli:main"` (keep `mcp-score`), update README
   install lines (`pip install mcp-score-cli`, `uvx mcp-score-cli check ...` —
   note `uvx mcp-score-cli` runs the same-named script, which is why step 3's
   extra script matters), keep the `mcp-name:` comment.
4. Add `.github/workflows/publish.yml`: build sdist+wheel, publish with
   `pypa/gh-action-pypi-publish@release/v1`, job permission `id-token: write`,
   environment `pypi`, trigger on release/tag. No API token stored.
5. First publish creates the project; then update `server.json` identifier and
   do §1. Optionally rehearse on TestPyPI (separate account + pending publisher).
Sources: https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/ ·
https://github.com/python/packaging.python.org/blob/main/source/guides/publishing-package-distribution-releases-using-github-actions-ci-cd-workflows.rst

### npm steps (wrapper, later)

npm trusted publishing cannot create the first version — the package must
exist first, so: npm account + 2FA → build a thin wrapper package
(`package.json` with `name`, `bin: {mcp-score: ...}`, `mcpName`,
`publishConfig.access: public` if scoped) whose shim locates `uvx`/`pipx`/
Python and execs the real CLI (competitor `mcpscore` does exactly this via
`@mcp-box/mcpscore`) → `npm publish --access public` manually once → then
configure Trusted Publisher (package Settings → Trusted Publisher → GitHub
Actions: owner/repo/workflow filename; needs npm ≥11.5.1 and `id-token: write`)
for subsequent releases. Check `npm view mcp-score-cli` again immediately
before publishing; 404 today is not a reservation.
Sources: https://github.com/ephemeral-ai-lab/dsh-plugins/blob/HEAD/docs/how-to/publish-npm-packages.md ·
https://icons.xerobi.com/docs/publishing/npm/

## 3. GitHub features

**Topics** (max 20, lowercase/hyphens, ≤50 chars; set via About box or
`gh repo edit --add-topic`). Proposed set, all literally true:
`mcp`, `model-context-protocol`, `mcp-server`, `mcp-tools`, `ai-agents`,
`llm-tools`, `security`, `security-audit`, `linter`, `code-quality`,
`developer-tools`, `cli`, `python`, `github-action`, `ci`, `badge`,
`static-analysis`, `agent-tools`, `open-source`, `mit-license` (drop the last
two if they feel like stuffing; quality over count). Also set About
description ("Audit MCP servers: quality & security score out of 100, with
findings, badge and CI gate") and website `https://mcp-score.pages.dev`, plus
a social preview image (existing `assets/logo-400.png` / site `og.png`).
Source: https://docs.github.com/en/enterprise-server@3.21/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/classifying-your-repository-with-topics

**Collections: no self-submit.** GitHub Explore topics/collections are curated
in `github/explore`; you may PR improvements to an existing collection or
propose a new one, but adding your own repo to a collection is editorial, the
PR template must be complete, and self-promotional additions are exactly what
reviewers reject. Not a channel for a 1-star repo; revisit only if a relevant
collection (e.g. an MCP/AI-agents collection) exists and the repo has traction.
Sources: https://github.com/github/explore/blob/main/CONTRIBUTING.md ·
https://github.com/github/explore

**Release v0.10.0 + Marketplace + floating `v1`** (one sitting, web UI):
1. Tag the release commit `v0.10.0`; create the floating tag on the same commit:
   `git tag v1 && git push origin v1` (later releases: `git tag -f v1 && git push origin v1 --force`).
   Keep `v1` as a plain tag, never a Release itself, so it stays movable
   (immutable-release settings would otherwise freeze it).
2. Releases → Draft a new release → select existing tag `v0.10.0` (re-select
   after accepting the Marketplace Developer Agreement — the form resets the
   tag) → tick **Publish this Action to the GitHub Marketplace** → categories:
   **Security** (primary), **Code quality** (secondary) → paste
   `RELEASE-v0.10.0.md` as notes → Publish. 2FA required; Marketplace
   publication cannot be done via API/CLI.
3. Eligibility already met: public repo, single root `action.yml`, unique name
   "MCP Score" (not a user/org/category name), branding icon/color present,
   README present. Listing appears immediately, no review queue.
4. Optimization: Marketplace page renders the README — the first screen should
   show the `uses: banderBR/mcp-score@v1` snippet and inputs table (already in
   README §GitHub Action); keep action `description` keyword-rich ("Audit an
   MCP server for quality and security, score it out of 100, and gate CI") —
   already good. Each future release: re-tick the Marketplace box.
Sources: https://github.com/trendtweekers/mintpdf/blob/HEAD/content/posts/publish-github-action-marketplace.md ·
https://www.devstuffs.com/github-actions/reusability-and-custom-actions/versioning-and-publishing-actions/ ·
https://willibrandon.github.io/picket/generated/marketplaces/

## 4. Badges

Already shipped: offline SVG + shields.io **endpoint** JSON (`docs/badge.md`),
plus the Glama badge in README. That endpoint support is the distribution
mechanic — every audited server that commits the JSON advertises the tool.
Improve the funnel, not the badge count: make `mcp-score init` print the
endpoint-badge snippet with the raw-GitHub URL pre-filled, and put the same
snippet on the website's result page (copy-paste, no personal voice).

- **badges/awesome-badges**: inclusion requires the project be publicly
  available ≥3 months **and in use in ≥3 independent public repositories**.
  Not eligible yet; revisit when three external repos carry the badge.
  Source: https://github.com/badges/awesome-badges
- **shields.io native service badge** (`/mcp-score/...`): possible via PR to
  badges/shields (service class + tests + OpenAPI entry; left side must be a
  lowercase noun, not advertising; data from a documented API only). That
  implies hosting a public score API (the Worker in §1D could serve
  `GET /badge?url=...` JSON). High effort, backlog-heavy review — only after
  the hosted endpoint exists and has users. The endpoint badge already covers
  the need.
  Sources: https://github.com/badges/shields · https://contributing.shields.io/tutorial-TUTORIAL.html
- **Glama score badge**: already embedded; it re-scores on commits. Keep.
  Source: https://mcp-hunter.com/docs/mcp-server-badge
- **OpenSSF Scorecard badge**: add the Scorecard Action with
  `publish_results: true`, badge at
  `https://api.scorecard.dev/projects/github.com/banderBR/mcp-score/badge`.
  Free, no voice. Caveat: at 1 star/no branch protection the score will be
  modest — run it, fix cheap checks (pinned actions, token permissions,
  SECURITY.md already exists), display only if respectable.
  Source: https://github.com/ossf/scorecard
- **OpenSSF Best Practices badge**: free questionnaire at bestpractices.dev
  (GitHub login, add repo URL, answer criteria with evidence links). Trust
  signal only; do after Scorecard.
  Source: https://openssf.org/tag/best-practices-badge/

## 5. Open-source / alternatives directories

| Directory | Free? | Personal voice? | Eligibility for MCP Score | Verdict |
|-----------|-------|-----------------|---------------------------|---------|
| LibHunt | Yes, no account; submit repo URL at libhunt.com/repo/submit, fill description/topics/website | No | Open-source public repo — fits (CLI/MCP servers explicitly suit it) | **Do it** (5 min). Ranking is mention-driven, so expect a quiet listing, but it's permanent. Sources: https://another.directory/where-to-launch/libhunt · https://submitbyhand.com/submit/libhunt-com |
| OSSInsight | Was free/no-signup analytics, collections via PR | No | — | **Skip**: search result reports the live service shut down 2026-12-04 (read-only archive). It was analytics, not discovery, anyway. Source: https://hokai.io/hub/tools/ossinsight |
| OpenSourceAlternative.to | Free waitlist 6+ months; $29 = 48h review (paid — excluded) | No (form: email, website, name, repo, proprietary product replaced) | Must be open-source, actively maintained, **self-hostable**, and an alternative to a named proprietary product. MCP Score is self-hostable in the loose sense but replaces no proprietary product — weak fit, likely rejected or queued forever | Skip / lowest priority. Sources: https://another.directory/where-to-launch/opensourcealternative-to · https://swipetolaunch.com/directories/opensourcealternative-to |
| AlternativeTo | Free submission; paid priority review (excluded) | Account + verified email; listing text is product description, not personal voice | Released, English, real product — fits; but free queue is several thousand apps / months, and value comes from being attached as an alternative to competitors (e.g. mcpscore) after approval | Optional, low priority; submit once, forget. Sources: https://saascity.io/directories/alternativeto · https://trydistribute.com/guides/alternativeto-add-your-app |
| SaaSHub | Free listing after manual approval; featured $99/mo (excluded) | Account required; form explicitly asks AI agents to have their human submit | **Blocker: rejects free subdomains** — `mcp-score.pages.dev` qualifies as one; also needs own domain + domain-email/meta verification for a followed link | Skip until a custom domain exists. Sources: https://saascity.io/directories/saashub · https://launchpigeon.com/blog/how-to-submit-to-saashub |
| Product Hunt | Free to launch | **Yes — inherently**: personal account under own name/photo, maker comment, be online all day answering comments, never ask for upvotes | Developer tools/open source/MCP servers are eligible and it suits a try-in-browser tool | **Excluded by the no-personal-voice rule.** Revisit only if Bandar lifts it for a launch day. Sources: https://launchwhere.com/listing/product-hunt · https://shiptodevs.com/articles/product-hunt-for-developer-tools |

## Bottom line

The single highest-leverage chain is: **PyPI `mcp-score-cli` (Trusted
Publisher) → fix `server.json` identifier → `mcp-publisher publish`**,
with the **v0.10.0 release + `v1` tag + Marketplace** in the same sitting and
**topics/About** as a 15-minute add-on. OCI/GHCR is the no-name-fight backup
(and a useful second package). Everything else is either a slow queue, a
maturity gate, a domain blocker, or personal voice in disguise.
