"""Generate a shields-style SVG badge for a score, fully offline.

Also emits the shields.io *endpoint* JSON schema, so a badge hosted via
``https://img.shields.io/endpoint?url=<your-json-url>`` always shows the
latest audited score without committing a new SVG each release.
"""

from __future__ import annotations

import html
import json


def _color(score: int) -> str:
    if score >= 90:
        return "#2ea043"  # green
    if score >= 80:
        return "#57ab5a"
    if score >= 70:
        return "#d29922"  # yellow
    if score >= 55:
        return "#db6d28"  # orange
    return "#cf222e"      # red


def badge_svg(score: int, grade: str, label: str = "MCP Score") -> str:
    value = f"{score}/100 ({grade})"
    # Approximate text widths at 11px Verdana, like shields.io.
    label_w = 7 + len(label) * 6
    value_w = 7 + len(value) * 6
    total = label_w + value_w
    color = _color(score)
    label_e = html.escape(label)
    value_e = html.escape(value)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="20" role="img" aria-label="{label_e}: {value_e}">
  <title>{label_e}: {value_e}</title>
  <linearGradient id="s" x2="0" y2="100%">
    <stop offset="0" stop-color="#bbb" stop-opacity=".1"/>
    <stop offset="1" stop-opacity=".1"/>
  </linearGradient>
  <clipPath id="r"><rect width="{total}" height="20" rx="3" fill="#fff"/></clipPath>
  <g clip-path="url(#r)">
    <rect width="{label_w}" height="20" fill="#555"/>
    <rect x="{label_w}" width="{value_w}" height="20" fill="{color}"/>
    <rect width="{total}" height="20" fill="url(#s)"/>
  </g>
  <g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="11">
    <text x="{label_w / 2}" y="15" fill="#010101" fill-opacity=".3">{label_e}</text>
    <text x="{label_w / 2}" y="14">{label_e}</text>
    <text x="{label_w + value_w / 2}" y="15" fill="#010101" fill-opacity=".3">{value_e}</text>
    <text x="{label_w + value_w / 2}" y="14">{value_e}</text>
  </g>
</svg>
"""


def _shields_color(score: int) -> str:
    """Named shields.io colors, matching the SVG thresholds above."""
    if score >= 90:
        return "brightgreen"
    if score >= 80:
        return "green"
    if score >= 70:
        return "yellow"
    if score >= 55:
        return "orange"
    return "red"


def badge_endpoint(score: int, grade: str, label: str = "MCP Score") -> dict:
    """shields.io endpoint payload: {schemaVersion, label, message, color}.

    Serve or commit this JSON and reference it as
    ``https://img.shields.io/endpoint?url=<url-encoded-json-url>``.
    """
    return {
        "schemaVersion": 1,
        "label": label,
        "message": f"{score}/100 ({grade})",
        "color": _shields_color(score),
    }


def badge_endpoint_json(score: int, grade: str, label: str = "MCP Score") -> str:
    return json.dumps(badge_endpoint(score, grade, label=label), indent=2) + "\n"
