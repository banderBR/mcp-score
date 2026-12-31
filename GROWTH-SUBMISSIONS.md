# MCP Score — New free, no-personal-voice growth channels

Researched 2027-01-01 (Asia/Riyadh). Constraints applied: free only, no
personal-voice posts/articles, no paid placement, no fake stars/spam,
maintainer disclosure in every submission, star-gated / agent-must-star
lists skipped. Nothing below repeats channels already submitted/live
(Glama, GitHub Marketplace, punkpeye PR #25690, TensorBlock, MobinX,
mcpHQ #2479, mcpservers.org, mcp.directory, Stack Registry,
abordage PR #616, NHTanvir PR #41, JoasASantos PR #56, Cline #5719).

Project facts used in all copy (from the repo README):
- Repo: https://github.com/banderBR/mcp-score — maintainer: banderBR
- Site: https://mcp-score.pages.dev (paste a link, get the score, no install)
- CLI + GitHub Action + MCP server (`mcp-score serve`, tools:
  score_server, score_tools, compare_scores, compare_servers,
  leaderboard_lookup); zero-dependency Python 3.10+, MIT.
- Leaderboard: 128 audited servers, median 72, only 4 in the A band.
- Note: PyPI name `mcp-score` is taken by another project; install is
  from GitHub today. Do not claim `pip install mcp-score` works.

Execution modes: **BROWSER** = needs the live browser (form/sign-in/
captcha). **FORK+PR** = fork the list repo, one-line edit, open PR
(GitHub connector can create the fork/PR; no issue-only route).
**ISSUE** = GitHub connector issue creation suffices.

---

## Ranked top 10 (by likely audience, acceptance odds noted separately)

### 1. MCP Market — BROWSER (form, no account)
- Why: largest MCP-specific directory found that is new to us; third
  parties checked Dec 2026 report 35,000+ servers listed and claim
  1M+ monthly visits (site's own claim, unverified by us).
- Free/eligibility: GitHub-repo submissions have a free queue
  (reported 4–6 weeks); $29 fast lane and $69 remote listing exist —
  **do not pay**. Sources conflict on whether the free lane is clearly
  labelled on the form, and the form reportedly pre-selects the $29
  option: the submitter must explicitly select the free queue and
  abort if only paid options appear.
- Route: https://mcpmarket.com/submit → MCP Server → GitHub repo.
- Evidence: https://another.directory/where-to-launch/mcp-market ·
  https://www.agentlaun.ch/directories/mcp-market/ ·
  https://submit.co/sites/mcpmarket.com

### 2. FutureTools — BROWSER (form + captcha, no account)
- Why: big general AI-tools directory (DR ~65–71 per Dec 2026 checks,
  ~4,800 tools); a listing page is permanent and searchable.
- Free/eligibility: submission free, human review, >75% rejected, no
  reply promised; resubmit once after a week if not listed. Product
  must be live and usable — the pages.dev site qualifies.
- Route: https://www.futuretools.io/submit-a-tool
- Evidence: https://launchwhere.com/listing/futuretools-io ·
  https://submitbyhand.com/submit/futuretools-io ·
  https://www.gappsy.com/directories/future-tools/

### 3. StackShare — BROWSER (owner sign-in GitHub/Google)
- Why: developer-tool directory, DR ~78–79; engineers browse stacks.
- Free/eligibility: listing and claiming free; claim verification by
  GitHub repo admin or domain email (GitHub route fits us). Some
  guides report the submit step erroring in Dec 2026 — retry later if
  it fails; do not pay for advertising.
- Route: https://stackshare.io/tools/new → "List a Tool" (the
  /tools/submit path reportedly redirects wrongly when logged out).
- Evidence: https://another.directory/where-to-launch/stackshare ·
  https://www.submittodirectories.org/directories/stackshare ·
  https://launchwhere.com/listing/stackshare

### 4. mahseema/awesome-ai-tools — FORK+PR
- Why: ~6,700-star AI-tools list; README explicitly invites makers:
  "Send a PR to this repo—it's free!" Section "Code with AI" /
  "Developer tools" fits. Activity: updated regularly (altern.ai
  newsletter); no CONTRIBUTING file, copy neighbouring line style.
- Route: fork, add one line in README.md under Code → Developer
  tools, PR. No star/badge/backlink requirement found.
- Evidence: https://github.com/mahseema/awesome-ai-tools (via
  https://raw.githubusercontent.com/mahseema/awesome-ai-tools/main/README.md) ·
  http://wireweek.io/submissions/places/awesome-ai-tools-mahseema

### 5. sdras/awesome-actions — FORK+PR
- Why: ~25K-star GitHub Actions list; MCP Score ships a GitHub
  Action, section Static Analysis → Security fits.
- Caveat: ~470 open PRs (28 Dec 2026) and no commit activity in the
  week of 17–24 Dec — audience is large but merge probability/timing
  is poor. Submit once, don't chase.
- Route: fork, append at end of the relevant category in README.md
  (contributing.md: end of category, one-line description, Title
  Case, useful PR title, commit body links the repo).
- Evidence: https://github.com/sdras/awesome-actions ·
  https://www.trackawesomelist.com/sdras/awesome-actions/

### 6. LibHunt — BROWSER (form; may need GitHub sign-in)
- Why: open-source project directory, DR ~64, language/topic pages
  (python.libhunt.com); it already indexes MCP Python projects, and
  the similarly-named competitor `mcpscore` is listed there — being
  absent means competitor-only visibility. Submit the exact repo URL
  so the listing is `banderBR/mcp-score`, not confused with mcpscore.
- Free/eligibility: free, single repo-URL field, details pulled from
  GitHub; no star threshold reported. Sources disagree on sign-in
  (none vs GitHub) — owner sign-in if asked.
- Route: https://www.libhunt.com/repo/submit
- Evidence: https://submitbyhand.com/submit/libhunt-com ·
  https://www.gappsy.com/directories/libhunt-vs-osalt/ ·
  https://www.libhunt.com/l/python/topic/mcp-tools

### 7. MCP Hunter — BROWSER (GitHub/Google sign-in)
- Why: exact-niche weekly launch board for MCP products; 10 free
  spots/week, human review, permanent archived week page. Audience
  smaller than top 6 but highest intent. Optional $19 featured —
  skip. Badge fast-track exists (embed their badge/link) — optional,
  only if owner agrees to add the badge; free queue works without it
  (wait up to ~4 weeks).
- Fields: name, tagline ≤60 chars, categories (Developer tools),
  stdio command `mcp-score serve` (shown as text, not run) or repo/
  docs URL, tool list. Must expose ≥1 real tool — we expose 5.
- Route: https://mcp-hunter.com/submit
- Evidence: https://mcp-hunter.com/docs/submit-new-mcp-server ·
  https://mcp-hunter.com/llms.txt

### 8. Stormproof (+ mcpserverlist.dev) — BROWSER (form + email confirm, or GitHub sign-in)
- Why: human-reviewed open-source MCP directory; approved servers
  also appear on mcpserverlist.dev and get a live README badge
  (badge ecosystem). Free; checks run in ~1 minute, human review
  usually within a few days.
- Eligibility: public GitHub repo with own source, OSI licence (MIT
  ✓), commit in last 6 months ✓, real tools ✓.
- Route: https://stormproofmcp.com/submit (repo URL + email for
  confirmation link, valid 24h; or Continue with GitHub).
- Evidence: https://stormproofmcp.com/guides/how-to-submit-mcp-server ·
  https://stormproofmcp.com/where-to-submit-mcp-server

### 9. basitalisandhu/awesome-agent-security — FORK+PR
- Why: agent-security list with a dedicated "Scanners for MCP
  servers and skills" section — exact fit; entries verified on
  GitHub, one-sentence descriptions, maintained/documented projects.
  Smaller/newer list (created Oct 2026) but precisely targeted.
- Route: fork, add `- mcp-score - <one sentence>` style line (match
  neighbouring entries, which link the project name) in that section
  of README.md, PR with maintainer disclosure. Check contributing.md
  at submit time for any new criteria.
- Evidence: https://github.com/basitalisandhu/awesome-agent-security

### 10. AIM-Intelligence/awesome-mcp-security — FORK+PR
- Why: MCP-security curation with a Tools section listing MCP-scan,
  MCP-Shield etc.; contributions welcome per README/CONTRIBUTING.
  Activity signal weaker (last crawl ~22 days before research) —
  hence #10.
- Route: fork, add one Tools line in README.md, PR.
- Evidence: https://github.com/AIM-Intelligence/awesome-mcp-security/

Also viable later (not top 10): DevHunt free permanent listing
(devhunt.org, sign-in; free launch queue reported 6–12 months —
listing page only, skip $49 launch; evidence
https://devhunt.org/blog/tools-developers-guide-launches-on-devhunt),
AlternativeTo free suggestion (account + verified email, months-long
free queue, single-purpose tools sometimes declined; evidence
https://launchdirs.app/directories/alternativeto),
habitoai/awesome-mcp-servers (25 stars, last push 5 Dec 2026, many
open issues — low value), AlexMili/Awesome-MCP Tools table (165
stars, refreshed 27 Dec 2026), yzfly/Awesome-MCP-ZH (needs Chinese
description), utilzyhubtools/awesome-online-tools (free PR to
_data/tools.json, browser-tool fit is partial).

## Skipped / ineligible / pending decision
- **Star-gated (skip per constraints):** JustMCP (public star
  required before merge — https://justmcp.openany.si/submit/),
  punkpeye/awesome-remote-mcp-servers (star + Glama connector +
  website backlink required), ToolSDK registry (star required),
  JMcrafter26/awesome-ai-tools (<50-star own repo = "advertising",
  plus no AI-agent PRs).
- **Ineligible today:** mre/awesome-static-analysis (>20 stars,
  >1 contributor, ≥3 months old — revisit later); SaaSHub (rejects
  free subdomains like pages.dev; also asks agents to have their
  human submit); Claude Connectors Directory (paid Claude plan +
  remote HTTPS server); ChatGPT plugin directory (verified identity,
  domain, video); Docker MCP Catalog (archived 16 Dec 2026, closed);
  PulseMCP (submissions paused — will ingest from official registry).
- **Pending owner decision (sign-in):** LobeHub MCP Marketplace and
  cursor.directory / Grok Build Directory — both need owner sign-in,
  as already noted. Official MCP Registry publish (mcp-publisher +
  server.json already in repo) remains blocked on the PyPI/GitHub
  issue noted previously; it is the single highest-leverage item
  once unblocked because Glama/mcp.directory/PulseMCP/ZeroINTO ingest
  from it.
- **Paid (skip):** mcp.so form, Smithery/Arcade, MCP Market fast
  lane, MCP Hunter featured, DevHunt launch, Uneed/OpenHunts queues
  (free waits measured in many months).

---

## Ready-to-submit content — top 6

Maintainer disclosure line used everywhere (adapt only where a form
has no free-text field; then it goes in the description):
"Disclosure: submitted by the maintainer of MCP Score (banderBR)."

### 1. MCP Market (BROWSER — https://mcpmarket.com/submit)
Steps: MCP Server → GitHub repo → paste repo URL + email → select
**Free Queue** explicitly (form may pre-select $29; abort if no free
option is shown). Search the site first for an existing listing.
- GitHub repository URL: https://github.com/banderBR/mcp-score
- Email: <maintainer email — owner fills in>
- Try Now link (only if a free field asks): https://mcp-score.pages.dev
- If a description field appears:
  "MCP Score audits any MCP server and scores it out of 100 for
  documentation, schema quality, security and spec compliance, with
  actionable findings. CLI, GitHub Action, MCP server and a free web
  checker with a leaderboard of 128 audited servers (median 72, only
  4 in the A band). Disclosure: submitted by the maintainer of MCP
  Score (banderBR)."

### 2. FutureTools (BROWSER — https://www.futuretools.io/submit-a-tool)
- Your name: (optional — leave blank or "banderBR")
- Tool name: MCP Score
- Tool URL: https://mcp-score.pages.dev
- Short description: "Free checker that audits any MCP server and
  scores it out of 100 for quality and security, with a leaderboard
  of 128 audited servers. Open source; also a CLI, GitHub Action and
  MCP server. Submitted by the maintainer (banderBR)."
- Category: Generative Code (or Developer Tools / Other if offered)
- Pricing: Open Source
- Email: <maintainer email — owner fills in>
- Newsletter checkbox: leave unticked. Complete captcha, submit once;
  if not listed in a week, may resubmit once.

### 3. StackShare (BROWSER, owner GitHub sign-in — https://stackshare.io/tools/new → List a Tool)
Search "MCP Score" first; claim instead of duplicating if a page
exists. Correct any auto-filled fields from the site.
- Name: MCP Score
- Website: https://mcp-score.pages.dev
- Repository: https://github.com/banderBR/mcp-score
- One-line description: "Audit any MCP server in one command — a
  quality and security score out of 100 with actionable findings."
- Description: "MCP Score checks MCP (Model Context Protocol)
  servers over stdio and Streamable HTTP and scores documentation,
  schema quality, security and spec compliance out of 100. Use it as
  a zero-dependency Python CLI, a GitHub Action score gate with SARIF
  output, an MCP server your agent can call, a README badge, or the
  free web checker. Includes a leaderboard of 128 audited servers
  (median 72, only 4 in the A band), side-by-side compare and ranked
  fix plans. MIT licensed. Disclosure: submitted by the maintainer
  of MCP Score (banderBR)."
- Category: Developer Tools / Code Quality / Security (pick closest
  offered)
- Features: score out of 100 with per-category breakdown; security
  findings (tool poisoning, hidden instructions, unsafe hints);
  CI gate (--min-score, SARIF/JUnit); badge generation; leaderboard
  and compare; 9-language web checker, no install.
- Logo: use repo asset (examples/mcp-score-badge.svg is a badge, not
  a logo — upload a square PNG export if the form requires one).

### 4. mahseema/awesome-ai-tools (FORK+PR — README.md, Code → Developer tools)
Entry line (their format):
```markdown
- [MCP Score](https://mcp-score.pages.dev) - Free open-source checker that audits MCP servers and scores them out of 100 for quality and security, with a leaderboard of 128 audited servers; also a CLI, GitHub Action and MCP server.
```
PR title: `Add MCP Score to Developer tools`
PR body:
```markdown
Adds MCP Score under Code → Developer tools.

MCP Score audits Model Context Protocol servers (stdio and
Streamable HTTP) and scores documentation, schema quality, security
and spec compliance out of 100, with actionable findings. Free web
checker, zero-dependency Python CLI, GitHub Action and MCP server;
leaderboard of 128 audited servers (median 72, only 4 in the A band).

Repo: https://github.com/banderBR/mcp-score (MIT)
Disclosure: I am the maintainer of MCP Score (banderBR).
```

### 5. sdras/awesome-actions (FORK+PR — README.md, Static Analysis → Security, append at end of category)
Entry line (their format, Title Case, one line):
```markdown
- [MCP Score](https://github.com/banderBR/mcp-score) - Audit MCP servers in CI and gate on a quality and security score out of 100, with SARIF output for code scanning.
```
PR title: `Add MCP Score to Static Analysis > Security`
Commit message body must link the repo (per contributing.md):
```
Add MCP Score to Static Analysis > Security

https://github.com/banderBR/mcp-score
```
PR body:
```markdown
Adds MCP Score at the end of Static Analysis → Security.

The action audits an MCP (Model Context Protocol) server and fails
the build below a configurable score threshold; findings cover
documentation, schema quality, security (e.g. hidden instructions in
tool descriptions, unsafe tool hints) and spec compliance, with
SARIF/JUnit output. Zero-dependency Python, MIT.

Disclosure: I am the maintainer of MCP Score (banderBR).
```
Note: ~470 open PRs on this list — expect a long wait; submit once.

### 6. LibHunt (BROWSER — https://www.libhunt.com/repo/submit)
Search LibHunt for `banderBR/mcp-score` first (do not confuse with
the existing `mcpscore` project). Sign in with GitHub if asked.
- Repo URL (only field): https://github.com/banderBR/mcp-score
- If a note/description field appears: "MCP Score by banderBR —
  audits MCP servers and scores them out of 100 (CLI, GitHub Action,
  MCP server, free web checker at mcp-score.pages.dev). Disclosure:
  submitted by the maintainer."
Before submitting, confirm the GitHub repo description reads well —
LibHunt pulls name/description/language from GitHub.
