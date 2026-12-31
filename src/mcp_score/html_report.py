"""Standalone HTML report: one self-contained page, no external assets.

v0.9.0 redesign: grade ring, stat chips, category bars, findings grouped
by severity with counts, ranked fixes, and light/dark via
``prefers-color-scheme``. Everything is inline (CSS in a <style> block, no
scripts, no web fonts) so the file can be shared, emailed, screenshotted,
or committed as-is. All server-supplied text is HTML-escaped — an audited
server must not be able to inject markup into its own report.
"""

from __future__ import annotations

import html
import math

from .checker import Report

_GRADE_COLORS = {"A": "#2ea043", "B": "#57ab5a", "C": "#d29922",
                 "D": "#db6d28", "F": "#f85149"}
_SEVERITY_ICON = {"error": "✗", "warning": "⚠", "info": "·"}
_SEVERITY_LABEL = {"error": "Errors", "warning": "Warnings", "info": "Info"}


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _ring(score: int, grade: str, color: str) -> str:
    """SVG grade ring: arc length proportional to the score."""
    radius = 52
    circumference = 2 * math.pi * radius
    filled = circumference * max(0, min(100, score)) / 100
    return f"""<svg class="ring" viewBox="0 0 128 128" role="img"
  aria-label="Score {score} of 100, grade {_esc(grade)}">
  <circle cx="64" cy="64" r="{radius}" fill="none" stroke="var(--track)" stroke-width="12"/>
  <circle cx="64" cy="64" r="{radius}" fill="none" stroke="{color}" stroke-width="12"
    stroke-linecap="round" stroke-dasharray="{filled:.1f} {circumference:.1f}"
    transform="rotate(-90 64 64)"/>
  <text x="64" y="62" text-anchor="middle" class="ring-score">{score}</text>
  <text x="64" y="84" text-anchor="middle" class="ring-grade">grade {_esc(grade)}</text>
</svg>"""


def render_html(report: Report, generated: str = "") -> str:
    """Render a full HTML document for one audit report."""
    color = _GRADE_COLORS.get(report.grade, "#888")
    title = f"MCP Score — {report.server_name} {report.server_version}".strip()

    category_rows = []
    for cat in report.categories:
        pct = max(0.0, min(100.0, cat.pct))
        category_rows.append(
            f'<div class="cat"><span class="cat-name">{_esc(cat.name)}</span>'
            f'<span class="bar"><span class="fill" style="width:{pct:.0f}%"></span></span>'
            f'<span class="cat-score">{cat.earned:g}/{cat.possible:g}</span>'
            f'<span class="cat-pct">{pct:.0f}%</span></div>')

    stats = report.annotation_stats or {}
    chips = [
        f"{report.tool_count} tools",
        f"{report.prompt_count} prompts",
        f"{report.resource_count} resources",
        f"~{report.token_estimate} tokens of context",
    ]
    if stats:
        chips.append(f"{stats.get('annotated', 0)}/{stats.get('tools', 0)} annotated "
                     f"({stats.get('coveragePct', 0)}%)")
        chips.append(f"readOnly {stats.get('readOnly', 0)} · "
                     f"destructive {stats.get('destructive', 0)} · "
                     f"openWorld {stats.get('openWorld', 0)}")
    chips_html = "".join(f'<span class="chip">{_esc(c)}</span>' for c in chips)

    if report.findings:
        groups = []
        for severity in ("error", "warning", "info"):
            items = [f for f in report.findings if f.severity == severity]
            if not items:
                continue
            lis = []
            for f in items:
                where = f' <code>{_esc(f.tool)}</code>' if f.tool else ""
                code = f' <span class="code">{_esc(f.code)}</span>' if f.code else ""
                lis.append(
                    f'<li class="finding {_esc(severity)}">'
                    f'<span class="icon">{_SEVERITY_ICON.get(severity, "?")}</span> '
                    f'<strong>{_esc(severity)}</strong>{where}: {_esc(f.message)}{code}</li>')
            groups.append(
                f'<h3 class="sev {_esc(severity)}">{_SEVERITY_LABEL[severity]} '
                f'({len(items)})</h3>\n<ul>\n' + "\n".join(lis) + "\n</ul>")
        findings_html = "\n".join(groups)
    else:
        findings_html = '<ul><li class="finding info">No findings.</li></ul>'

    fix_items = []
    for g in report.suggestions():
        if g["points"] <= 0:
            continue
        tools = ""
        if g["tools"]:
            shown = ", ".join(g["tools"][:4])
            tools = f' <span class="code">{_esc(shown)}{"…" if len(g["tools"]) > 4 else ""}</span>'
        fix_items.append(
            f'<li class="finding fix"><strong>+~{g["points"]:g} pts</strong> '
            f'({g["count"]} finding(s)): {_esc(g["fix"])}{tools}</li>')
    fixes_html = ""
    if fix_items:
        fixes_html = ("  <h2>How to raise the score</h2>\n  <ul>\n"
                      + "\n".join(fix_items) + "\n  </ul>\n")

    generated_line = f"Generated {_esc(generated)} · " if generated else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)}</title>
<style>
  :root {{
    --bg: #f6f8fa; --card: #ffffff; --text: #1f2328; --muted: #59636e;
    --border: #d8dee4; --track: #eaeef2; --chip: #eaeef2;
    --error: #cf222e; --warning: #bf8700; --info: #8b949e; --link: #0969da;
    --grade: {color};
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --bg: #0d1117; --card: #161b22; --text: #e6edf3; --muted: #8b949e;
      --border: #30363d; --track: #21262d; --chip: #21262d;
      --error: #f85149; --warning: #d29922; --link: #58a6ff;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
         margin: 0; padding: 2rem 1rem; background: var(--bg); color: var(--text); }}
  main {{ max-width: 820px; margin: 0 auto; background: var(--card);
          border: 1px solid var(--border); border-radius: 1rem;
          padding: 2rem; box-shadow: 0 8px 32px rgba(0,0,0,.12); }}
  h1 {{ font-size: 1.5rem; margin: 0 0 .25rem; overflow-wrap: anywhere; }}
  .meta {{ color: var(--muted); font-size: .9rem; margin: 0 0 1.25rem; }}
  .hero {{ display: flex; gap: 2rem; align-items: center; flex-wrap: wrap; }}
  .ring {{ width: 160px; height: 160px; flex: none; }}
  .ring-score {{ font-size: 2.6rem; font-weight: 800; fill: var(--grade); }}
  .ring-grade {{ font-size: .95rem; fill: var(--muted); }}
  .score-line {{ font-size: 1.1rem; font-weight: 700; color: var(--grade); margin: 0 0 .75rem; }}
  .chips {{ display: flex; flex-wrap: wrap; gap: .45rem; }}
  .chip {{ background: var(--chip); border: 1px solid var(--border);
           border-radius: 999px; padding: .2rem .7rem; font-size: .85rem; }}
  .cats {{ flex: 1; min-width: 260px; }}
  .cat {{ display: flex; align-items: center; gap: .75rem; margin: .55rem 0; }}
  .cat-name {{ width: 10rem; }}
  .bar {{ flex: 1; height: .8rem; background: var(--track); border-radius: .4rem; overflow: hidden; }}
  .fill {{ display: block; height: 100%; background: var(--grade); border-radius: .4rem; }}
  .cat-score {{ width: 4rem; text-align: right; font-variant-numeric: tabular-nums; }}
  .cat-pct {{ width: 3rem; text-align: right; color: var(--muted);
              font-variant-numeric: tabular-nums; }}
  h2 {{ font-size: 1.15rem; margin-top: 2rem; }}
  h3.sev {{ font-size: 1rem; margin: 1.25rem 0 .4rem; }}
  h3.sev.error {{ color: var(--error); }}
  h3.sev.warning {{ color: var(--warning); }}
  h3.sev.info {{ color: var(--muted); }}
  ul {{ list-style: none; padding: 0; margin: 0; }}
  .finding {{ padding: .5rem .7rem; border-left: 3px solid var(--border);
              margin: .35rem 0; background: var(--bg);
              border-radius: 0 .4rem .4rem 0; overflow-wrap: anywhere; }}
  .finding.error {{ border-left-color: var(--error); }}
  .finding.warning {{ border-left-color: var(--warning); }}
  .finding.info {{ color: var(--muted); }}
  .finding.fix {{ border-left-color: var(--grade); }}
  .code {{ color: var(--muted); font-size: .82rem; }}
  code {{ background: var(--chip); padding: .05rem .3rem; border-radius: .3rem; }}
  footer {{ color: var(--muted); font-size: .85rem; margin-top: 2.5rem; }}
  footer a {{ color: var(--link); }}
  @media (max-width: 560px) {{
    main {{ padding: 1.25rem; }}
    .cat-name {{ width: 7.5rem; }}
    .hero {{ justify-content: center; text-align: center; }}
    .chips {{ justify-content: center; }}
  }}
</style>
</head>
<body>
<main>
  <h1>{_esc(title)}</h1>
  <p class="meta">transport: {_esc(report.transport)} · protocol: {_esc(report.protocol_version or '?')}</p>
  <div class="hero">
    {_ring(report.score, report.grade, color)}
    <div class="cats">
      <p class="score-line">{report.score}/100 · grade {_esc(report.grade)}</p>
      {chr(10).join(category_rows)}
      <div class="chips" style="margin-top:1rem">{chips_html}</div>
    </div>
  </div>
  <h2>Findings ({len(report.findings)})</h2>
{findings_html}
{fixes_html}
  <footer>{generated_line}Audited with
  <a href="https://github.com/banderBR/mcp-score">MCP Score</a> — scores grade
  documentation, schema quality, security annotations, and spec compliance.
  A high score is not a runtime safety guarantee.</footer>
</main>
</body>
</html>
"""
