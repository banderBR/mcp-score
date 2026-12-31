"""Optional project config: mcp-score.toml.

Example:

    min-score = 80
    preset = "balanced"            # strict | balanced | lenient (gate floors)
    fail-on = ["security=85"]      # per-category percent floors
    ignore = ["doc.undocumented-parameter", "schema.additional-properties"]

`min-score` is the CI gate used when --min-score is not passed.
`ignore` lists finding rule codes to suppress; the points those findings
cost are added back to their category (capped at the category maximum),
so ignoring a rule you have consciously accepted does not punish the score.

Zero dependencies: uses tomllib on Python 3.11+, with a small fallback
parser for the flat key/value subset above on 3.10.
"""

from __future__ import annotations

import os
import re

from .checker import Report

DEFAULT_CONFIG_NAME = "mcp-score.toml"

_CATEGORY_BY_FINDING = {
    "documentation": "Documentation",
    "schema": "Schema quality",
    "security": "Security",
    "spec": "Spec compliance",
}


def _parse_fallback(text: str) -> dict:
    """Parse the flat subset: key = int | "str" | true/false | ["a", "b"]."""
    data: dict = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("["):
            continue
        match = re.match(r"^([A-Za-z0-9_-]+)\s*=\s*(.+)$", line)
        if not match:
            raise ValueError(f"cannot parse config line: {line!r}")
        key, raw = match.group(1), match.group(2).strip()
        if raw.startswith("["):
            data[key] = re.findall(r'"([^"]*)"|\'([^\']*)\'', raw)
            data[key] = [a or b for a, b in data[key]]
        elif raw.startswith(('"', "'")):
            data[key] = raw.strip("\"'")
        elif raw in ("true", "false"):
            data[key] = raw == "true"
        else:
            try:
                data[key] = int(raw)
            except ValueError:
                data[key] = float(raw)
    return data


def load_config(path: str | None = None) -> dict:
    """Load config from `path`, or ./mcp-score.toml if it exists.

    Returns {} when no config file is found (and none was requested).
    Raises OSError/ValueError for an explicitly requested unreadable file.
    """
    if path is None:
        if not os.path.exists(DEFAULT_CONFIG_NAME):
            return {}
        path = DEFAULT_CONFIG_NAME
    with open(path, "rb") as fh:
        raw = fh.read()
    try:
        import tomllib
    except ModuleNotFoundError:  # Python 3.10
        data = _parse_fallback(raw.decode("utf-8"))
    else:
        try:
            data = tomllib.loads(raw.decode("utf-8"))
        except Exception as exc:
            raise ValueError(f"invalid TOML in {path}: {exc}") from exc
    # Accept a [tool.mcp-score] table as well as flat keys.
    table = data.get("tool", {}).get("mcp-score") if isinstance(data.get("tool"), dict) else None
    if isinstance(table, dict):
        merged = dict(table)
        merged.update({k: v for k, v in data.items() if k != "tool"})
        data = merged
    config: dict = {}
    min_score = data.get("min-score", data.get("min_score"))
    if min_score is not None:
        config["min_score"] = int(min_score)
    ignore = data.get("ignore") or []
    if not isinstance(ignore, list) or not all(isinstance(x, str) for x in ignore):
        raise ValueError("config 'ignore' must be a list of rule-code strings")
    config["ignore"] = list(ignore)
    preset = data.get("preset")
    if preset is not None:
        if not isinstance(preset, str):
            raise ValueError("config 'preset' must be a string (strict|balanced|lenient)")
        config["preset"] = preset
    fail_on = data.get("fail-on", data.get("fail_on")) or []
    if isinstance(fail_on, dict):  # [fail-on] security = 85 table form
        fail_on = [f"{k}={v}" for k, v in fail_on.items()]
    if not isinstance(fail_on, list) or not all(isinstance(x, str) for x in fail_on):
        raise ValueError("config 'fail-on' must be a list like [\"security=85\"] "
                         "or a [fail-on] table")
    config["fail_on"] = list(fail_on)
    return config


def apply_ignore(report: Report, ignore_codes: list[str]) -> int:
    """Drop findings whose code is ignored; add their points back (capped).

    Returns how many findings were suppressed.
    """
    if not ignore_codes:
        return 0
    codes = set(ignore_codes)
    kept, removed = [], []
    for finding in report.findings:
        (removed if finding.code in codes else kept).append(finding)
    if not removed:
        return 0
    report.findings = kept
    by_name = {c.name: c for c in report.categories}
    for finding in removed:
        category = by_name.get(_CATEGORY_BY_FINDING.get(finding.category, ""))
        if category is not None and finding.points:
            category.earned = round(
                min(category.possible, category.earned + finding.points), 1)
    return len(removed)
