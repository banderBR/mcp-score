"""CI gate presets and per-category thresholds.

A single overall ``--min-score`` can hide a weak category: a server can
score 85 overall while its Security category sits at 40%. Presets bundle
sensible floors, and ``--fail-on security=85`` sets them individually.

Category thresholds are percentages of that category's points
(e.g. ``security=85`` means at least 85% of the 30 security points).
"""

from __future__ import annotations

from .checker import Report

CATEGORY_ALIASES = {
    "documentation": "Documentation",
    "doc": "Documentation",
    "docs": "Documentation",
    "schema": "Schema quality",
    "schema-quality": "Schema quality",
    "security": "Security",
    "spec": "Spec compliance",
    "spec-compliance": "Spec compliance",
    "compliance": "Spec compliance",
}

PRESETS: dict[str, dict] = {
    # For servers you ship to other people: A overall, no weak category.
    "strict": {
        "min_score": 90,
        "fail_on": {"Documentation": 80, "Schema quality": 80,
                    "Security": 90, "Spec compliance": 90},
    },
    # Sensible default gate for a public server.
    "balanced": {
        "min_score": 80,
        "fail_on": {"Security": 80},
    },
    # Early development: catch disasters, allow rough edges.
    "lenient": {
        "min_score": 60,
        "fail_on": {},
    },
}


def parse_fail_on(items: list[str] | None) -> dict[str, float]:
    """Parse ['security=85', 'doc=70'] into {category name: pct floor}."""
    floors: dict[str, float] = {}
    for raw in items or []:
        if "=" not in raw:
            raise ValueError(
                f"invalid --fail-on '{raw}', expected CATEGORY=PERCENT "
                f"(categories: {', '.join(sorted(set(CATEGORY_ALIASES)))})")
        name, _, value = raw.partition("=")
        category = CATEGORY_ALIASES.get(name.strip().lower())
        if category is None:
            raise ValueError(
                f"unknown --fail-on category '{name.strip()}'; use one of: "
                f"{', '.join(sorted(set(CATEGORY_ALIASES)))}")
        try:
            pct = float(value)
        except ValueError:
            raise ValueError(
                f"invalid --fail-on percent in '{raw}', expected a number 0-100") from None
        if not 0 <= pct <= 100:
            raise ValueError(f"--fail-on percent in '{raw}' must be between 0 and 100")
        floors[category] = pct
    return floors


def resolve_gates(preset: str | None = None,
                  min_score: int | None = None,
                  fail_on_items: list[str] | None = None,
                  config: dict | None = None) -> tuple[int | None, dict[str, float]]:
    """Merge config, preset, and CLI gates. CLI wins over preset wins over config."""
    config = config or {}
    preset_name = preset or config.get("preset")
    preset_def = {}
    if preset_name:
        if preset_name not in PRESETS:
            raise ValueError(
                f"unknown preset '{preset_name}'; use one of: "
                f"{', '.join(sorted(PRESETS))}")
        preset_def = PRESETS[preset_name]
    floors: dict[str, float] = {}
    floors.update(parse_fail_on(config.get("fail_on") or []))
    floors.update(preset_def.get("fail_on", {}))
    floors.update(parse_fail_on(fail_on_items))
    resolved_min = min_score
    if resolved_min is None:
        resolved_min = preset_def.get("min_score", config.get("min_score"))
    return resolved_min, floors


def evaluate_gates(report: Report, min_score: int | None,
                   floors: dict[str, float]) -> list[str]:
    """Return human-readable gate failures (empty list = all gates pass)."""
    failures = []
    if min_score is not None and report.score < min_score:
        failures.append(f"score {report.score} is below min-score {min_score}")
    by_name = {c.name: c for c in report.categories}
    for category, floor in floors.items():
        cat = by_name.get(category)
        if cat is None:
            failures.append(f"category '{category}' not present in report")
        elif cat.pct < floor:
            failures.append(
                f"{category} is {cat.pct:.0f}% ({cat.earned:g}/{cat.possible:g}), "
                f"below the {floor:g}% floor")
    return failures
