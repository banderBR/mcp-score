"""Standalone HTML report: one self-contained page, no external assets.

Everything is inline (CSS in a <style> block, no scripts, no web fonts) so
the file can be shared, emailed, or committed as-is. All server-supplied
text is HTML-escaped — an audited server must not be able to inject markup
into its own report.
"""

from __future__ import annotations

import html

from .checker import Report

_GRADE_COLORS = {"A": "#2ea043", "B": "#57ab5a", "C": "#d29922",
                 "D": "#db6d28", "F": "#f85149"}
_SEVERITY_ICON = {"error": "✗", "warning": "⚠", "info": "·"}


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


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
            f'<span class="cat-score">{cat.earned:g}/{cat.possible:g}</span></div>')

    findings = []
    for f in report.findings:
        where = f' <code>{_esc(f.tool)}</code>' if f.tool else ""
        findings.append(
            f'<li class="finding {_esc(f.severity)}">'
            f'<span class="icon">{_SEVERITY_ICON.get(f.severity, "?")}</span> '
            f'<strong>{_esc(f.severity)}</strong>{where}: {_esc(f.message)}</li>')
    findings_html = ("\n".join(findings) if findings
                     else '<li class="finding info">No findings.</li>')

    fix_items = []
    for g in report.suggestions():
        if g["points"] <= 0:
            continue
        fix_items.append(
            f'<li class="finding"><strong>+~{g["points"]:g} pts</strong> '
            f'({g["count"]} finding(s)): {_esc(g["fix"])}</li>')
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
  body {{ font-family: system-ui, -apple-system, "Segoe UI", sans-serif;
         margin: 0; padding: 2rem 1rem; background: #0d1117; color: #e6edf3; }}
  main {{ max-width: 760px; margin: 0 auto; }}
  h1 {{ font-size: 1.4rem; margin: 0 0 .25rem; }}
  .meta {{ color: #8b949e; font-size: .9rem; margin-bottom: 1.5rem; }}
  .score {{ display: flex; align-items: baseline; gap: .75rem; margin: 1rem 0; }}
  .score .number {{ font-size: 3.5rem; font-weight: 700; color: {color}; }}
  .score .grade {{ font-size: 1.25rem; color: {color}; border: 2px solid {color};
                   border-radius: .5rem; padding: .1rem .6rem; }}
  .cat {{ display: flex; align-items: center; gap: .75rem; margin: .4rem 0; }}
  .cat-name {{ width: 10rem; }}
  .bar {{ flex: 1; height: .8rem; background: #21262d; border-radius: .4rem; overflow: hidden; }}
  .fill {{ display: block; height: 100%; background: {color}; }}
  .cat-score {{ width: 4rem; text-align: right; font-variant-numeric: tabular-nums; }}
  h2 {{ font-size: 1.1rem; margin-top: 2rem; }}
  ul {{ list-style: none; padding: 0; }}
  .finding {{ padding: .45rem .6rem; border-left: 3px solid #30363d; margin: .35rem 0;
              background: #161b22; border-radius: 0 .4rem .4rem 0; }}
  .finding.error {{ border-left-color: #f85149; }}
  .finding.warning {{ border-left-color: #d29922; }}
  .finding.info {{ border-left-color: #30363d; color: #8b949e; }}
  code {{ background: #21262d; padding: .05rem .3rem; border-radius: .3rem; }}
  footer {{ color: #8b949e; font-size: .85rem; margin-top: 2.5rem; }}
  footer a {{ color: #58a6ff; }}
</style>
</head>
<body>
<main>
  <h1>{_esc(title)}</h1>
  <p class="meta">transport: {_esc(report.transport)} · protocol: {_esc(report.protocol_version or '?')}
  · tools: {report.tool_count} · prompts: {report.prompt_count} · resources: {report.resource_count}
  · estimated context cost of tool list: ~{report.token_estimate} tokens</p>
  <div class="score"><span class="number">{report.score}/100</span>
  <span class="grade">grade {_esc(report.grade)}</span></div>
  {chr(10).join(category_rows)}
  <h2>Findings ({len(report.findings)})</h2>
  <ul>
{findings_html}
  </ul>
{fixes_html}
  <footer>{generated_line}Audited with
  <a href="https://github.com/banderBR/mcp-score">MCP Score</a> — scores grade
  documentation, schema quality, security annotations, and spec compliance.
  A high score is not a runtime safety guarantee.</footer>
</main>
</body>
</html>
"""
