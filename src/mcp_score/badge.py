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


BADGE_STYLES = ("flat", "flat-square", "plastic", "for-the-badge")


def badge_svg(score: int, grade: str, label: str = "MCP Score",
              style: str = "flat") -> str:
    if style not in BADGE_STYLES:
        raise ValueError(f"unknown badge style '{style}' "
                         f"(choose from {', '.join(BADGE_STYLES)})")
    value = f"{score}/100 ({grade})"
    height = 28 if style == "for-the-badge" else 20
    font_size = 11 if style == "for-the-badge" else 11
    if style == "for-the-badge":
        label, value = label.upper(), value.upper()
    # Approximate text widths at 11px Verdana, like shields.io.
    char_w = 7 if style == "for-the-badge" else 6
    label_w = 7 + len(label) * char_w
    value_w = 7 + len(value) * char_w
    total = label_w + value_w
    color = _color(score)
    label_e = html.escape(label)
    value_e = html.escape(value)
    rx = 0 if style in ("flat-square", "for-the-badge") else 3
    gradient = "" if style in ("flat-square", "for-the-badge") else f"""
  <linearGradient id="s" x2="0" y2="100%">
    <stop offset="0" stop-color="#bbb" stop-opacity=".1"/>
    <stop offset="1" stop-opacity="{'.3' if style == 'plastic' else '.1'}"/>
  </linearGradient>"""
    overlay = "" if style in ("flat-square", "for-the-badge") else f"""
    <rect width="{total}" height="{height}" fill="url(#s)"/>"""
    text_y = height // 2 + 4
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="{height}" role="img" aria-label="{label_e}: {value_e}">
  <title>{label_e}: {value_e}</title>{gradient}
  <clipPath id="r"><rect width="{total}" height="{height}" rx="{rx}" fill="#fff"/></clipPath>
  <g clip-path="url(#r)">
    <rect width="{label_w}" height="{height}" fill="#555"/>
    <rect x="{label_w}" width="{value_w}" height="{height}" fill="{color}"/>{overlay}
  </g>
  <g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" font-size="{font_size}">
    <text x="{label_w / 2}" y="{text_y + 1}" fill="#010101" fill-opacity=".3">{label_e}</text>
    <text x="{label_w / 2}" y="{text_y}">{label_e}</text>
    <text x="{label_w + value_w / 2}" y="{text_y + 1}" fill="#010101" fill-opacity=".3">{value_e}</text>
    <text x="{label_w + value_w / 2}" y="{text_y}">{value_e}</text>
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


def badge_endpoint(score: int, grade: str, label: str = "MCP Score",
                   style: str = "flat") -> dict:
    """shields.io endpoint payload: {schemaVersion, label, message, color}.

    Serve or commit this JSON and reference it as
    ``https://img.shields.io/endpoint?url=<url-encoded-json-url>``.
    """
    if style not in BADGE_STYLES:
        raise ValueError(f"unknown badge style '{style}' "
                         f"(choose from {', '.join(BADGE_STYLES)})")
    return {
        "schemaVersion": 1,
        "label": label,
        "message": f"{score}/100 ({grade})",
        "color": _shields_color(score),
        "style": style,
    }


def badge_endpoint_json(score: int, grade: str, label: str = "MCP Score",
                        style: str = "flat") -> str:
    return json.dumps(badge_endpoint(score, grade, label=label, style=style),
                      indent=2) + "\n"
