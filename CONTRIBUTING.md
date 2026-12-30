# Contributing to MCP Score

Thanks for helping make MCP servers easier to trust. Issues and pull
requests are welcome.

## Most useful contributions

- **New checks** — with a real server (or a minimal tool list) that
  demonstrates the problem the check catches.
- **Scoring calibration** — a server you think is scored unfairly, with the
  report (`mcp-score check ... --json`) and your reasoning.
- **Example reports** — audits of popular servers for `examples/`, generated
  with the tool itself, unedited.
- **Bug reports** — the command you ran, what happened, what you expected.

## Ground rules

- **Zero runtime dependencies.** Standard library only, Python 3.10+.
  This is a feature: the tool must install anywhere in seconds.
- **Deterministic scoring.** No LLM judging, no network calls besides the
  server being audited, and never invoke the audited server's tools.
- **Honest findings.** Every deduction needs a finding that explains it in
  plain language. No invented scores, no shaming — findings tell the
  maintainer what to fix.
- **Tests for new rules.** A new checker rule needs a test showing it fires
  on a bad tool list and stays silent on a good one. MCP Score must keep
  scoring itself 100/100 (`mcp-score check --command "mcp-score serve"`).

## Development

```bash
git clone https://github.com/banderBR/mcp-score
cd mcp-score
PYTHONPATH=src python -m unittest discover -s tests
PYTHONPATH=src python -m mcp_score check --command "python tests/fake_server.py"
```

No build step and nothing to install for development. If you change scoring
weights, update the README table and `CHANGELOG.md` in the same PR, and say
why in the PR description.

## Pull requests

Keep PRs focused: one check, one fix, or one docs improvement per PR.
Describe what changed and how you verified it. CI runs the test suite on
every PR.
