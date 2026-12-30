"""`mcp-score init`: scaffold config + CI workflow + badge snippet in a repo.

Writes three things (never overwriting without --force):
  - mcp-score.toml                 (min-score gate + ignore list stub)
  - .github/workflows/mcp-score.yml (score gate + PR comment via the Action)
and prints the README badge snippet to paste.
"""

from __future__ import annotations

import os

CONFIG_TEMPLATE = """\
# MCP Score configuration — https://github.com/banderBR/mcp-score
min-score = {min_score}
# Rule codes you have consciously accepted, e.g.:
# ignore = ["doc.undocumented-parameter", "schema.additional-properties"]
ignore = []
"""

WORKFLOW_TEMPLATE = """\
name: MCP Score
on: [push, pull_request]
jobs:
  score:
    runs-on: ubuntu-latest
    permissions:
      contents: read
      pull-requests: write   # only needed for comment: "true"
    steps:
      - uses: actions/checkout@v4
      # - uses: actions/setup-node@v4    # uncomment if your server needs Node
      # - uses: actions/setup-python@v5  # uncomment if your server needs Python
      - uses: banderBR/mcp-score@v1
        with:
          command: "{command}"
          min-score: "{min_score}"
          comment: "true"
"""

BADGE_SNIPPET = """\
![MCP Score](mcp-score-badge.svg)
<!-- regenerate with: mcp-score badge --command "{command}" --output mcp-score-badge.svg -->
"""


def init_repo(directory: str = ".", command: str = "python -m my_server",
              min_score: int = 80, force: bool = False) -> dict:
    """Create scaffold files under directory. Returns {created, skipped, badge}."""
    files = {
        "mcp-score.toml": CONFIG_TEMPLATE.format(min_score=min_score),
        os.path.join(".github", "workflows", "mcp-score.yml"):
            WORKFLOW_TEMPLATE.format(command=command.replace('"', '\\"'),
                                     min_score=min_score),
    }
    created, skipped = [], []
    for relpath, content in files.items():
        path = os.path.join(directory, relpath)
        if os.path.exists(path) and not force:
            skipped.append(relpath)
            continue
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
        created.append(relpath)
    return {"created": created, "skipped": skipped,
            "badge": BADGE_SNIPPET.format(command=command)}
