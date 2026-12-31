"""Action plan: turn a report's findings into a prioritized checklist.

``mcp-score check --fix`` ranks fixes by points; ``mcp-score plan`` goes
further — it groups those fixes into Now / Next / Later, estimates the
effort, projects the score after each group, and drafts a concrete
example fix (plus a copy-paste JSON tool patch where one applies) for
every item, using the actual tool/parameter names from the report.

Grouping
--------
- **Now**: any error-severity finding, any ``security.*`` code, or a
  fix worth >= 2 points. These mislead agents or endanger users.
- **Next**: remaining fixes worth > 0 points.
- **Later**: 0-point polish (titles, examples, context cost, ...).

Effort heuristic
----------------
Minutes per finding by rule family (see ``_EFFORT_MINUTES``): a title is
~1 minute, a parameter description ~2, a tool description ~5, removing
injection/credential text ~15 (it needs a careful re-read), splitting a
destructive server ~60. An item's estimate is ``base x count`` capped at
240 minutes — batch edits get faster per tool, so the cap keeps huge
tool lists from producing absurd totals. Estimates are guidance, not
promises; points are the checker's own approximate recoverable points.

Inputs: a :class:`~mcp_score.checker.Report`, or a report dict as saved
by ``check --json``. A live Report carries a sanitized tools snapshot
(name/description/parameter types+descriptions/annotations) which makes
the drafted examples concrete; the snapshot is deliberately *not* part
of ``Report.to_dict()`` so shared reports don't leak full tool
descriptions, so plans built ``--from-report`` draft from finding tool
and parameter names instead.
"""

from __future__ import annotations

import json
import re

# Minutes per finding, by rule code; longest matching prefix wins, then
# the family default, then _DEFAULT_EFFORT.
_EFFORT_MINUTES = {
    "doc.no-title": 1,
    "doc.undocumented-parameter": 2,
    "doc.no-parameter-examples": 2,
    "doc.undocumented-prompt": 2,
    "doc.undocumented-resource": 2,
    "doc.no-description": 5,
    "doc.short-description": 5,
    "doc.duplicate-description": 5,
    "doc.near-duplicate-description": 5,
    "doc.bloated-description": 5,
    "doc.short-instructions": 5,
    "doc.no-instructions": 10,
    "doc.context-cost": 15,
    "schema.no-annotations": 3,
    "schema.additional-properties": 1,
    "schema.no-required": 3,
    "schema.untyped-parameter": 3,
    "schema.missing-input-schema": 15,
    "schema.no-output-schema": 10,
    "schema.empty-output-schema": 5,
    "security.injection": 15,
    "security.hidden-characters": 15,
    "security.credential-default": 15,
    "security.remote-code-execution": 10,
    "security.unconstrained-command": 10,
    "security.unconstrained-url": 10,
    "security.unconstrained-string": 5,
    "security.credential-parameter": 2,
    "security.unannotated-capability": 5,
    "security.annotation-coverage": 3,
    "security.excessive-permissions": 60,
    "security.all-open-world": 5,
    "spec.duplicate-tool-names": 10,
    "spec.confusable-tool-names": 10,
    "spec.bad-tool-name": 5,
    "spec.mixed-naming": 10,
}
_FAMILY_EFFORT = {"doc": 5, "schema": 3, "security": 10, "spec": 5}
_DEFAULT_EFFORT = 5
_EFFORT_CAP = 240  # per checklist item, however many findings it groups

_DESTRUCTIVE_WORDS = re.compile(
    r"\b(delete|remove|unlink|rmdir|wipe|destroy|drop|truncate|overwrite|"
    r"exec|execute|shell|bash|spawn|subprocess|run[_ ]?command)\b", re.I)
_WRITE_WORDS = re.compile(
    r"\b(write|create|update|insert|append|save|upload|send|post|publish|"
    r"move|rename|edit|set)\b", re.I)
_NETWORK_WORDS = re.compile(
    r"\b(fetch|http|https|request|download|upload|curl|webhook|url|api)\b", re.I)
_READ_WORDS = re.compile(
    r"\b(get|list|read|search|fetch|find|show|view|check|describe|lookup|"
    r"query|load|open)\b", re.I)
_HIDDEN_CHARS = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")
_PARAM_IN_MESSAGE = re.compile(r"[Pp]arameter '([^']+)'")


def _effort_minutes(codes: list[str], count: int) -> int:
    base = max((_EFFORT_MINUTES.get(
        code, _FAMILY_EFFORT.get(code.split(".", 1)[0], _DEFAULT_EFFORT))
        for code in codes), default=_DEFAULT_EFFORT)
    return min(_EFFORT_CAP, base * max(count, 1))


def _humanize(name: str) -> str:
    words = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name or "")
    words = re.sub(r"[_\-\.]+", " ", words).strip()
    return words[:1].upper() + words[1:] if words else "Tool"


def _normalize_tools(tools) -> dict[str, dict]:
    """Index raw MCP tools or snapshot entries by name, one shape either way."""
    by_name: dict[str, dict] = {}
    for tool in tools or []:
        if not isinstance(tool, dict) or not tool.get("name"):
            continue
        if "params" in tool:  # snapshot entry from checker.Report
            params = [p for p in tool.get("params") or [] if isinstance(p, dict)]
            entry = {
                "name": str(tool["name"]),
                "title": str(tool.get("title", "") or ""),
                "description": str(tool.get("description", "") or ""),
                "params": [{"name": str(p.get("name", "")),
                            "type": p.get("type") or "",
                            "description": str(p.get("description", "") or "")}
                           for p in params],
                "required": list(tool.get("required") or []),
                "annotations": dict(tool.get("annotations") or {}),
            }
        else:  # raw tool as returned by tools/list
            schema = tool.get("inputSchema") or {}
            props = schema.get("properties") or {}
            entry = {
                "name": str(tool["name"]),
                "title": str(tool.get("title", "") or
                             (tool.get("annotations") or {}).get("title", "") or ""),
                "description": str(tool.get("description", "") or ""),
                "params": [{"name": str(pname),
                            "type": (prop.get("type") or "") if isinstance(prop, dict) else "",
                            "description": str(prop.get("description", "") or "")
                            if isinstance(prop, dict) else ""}
                           for pname, prop in props.items()],
                "required": list(schema.get("required") or []),
                "annotations": dict(tool.get("annotations") or {}),
            }
        by_name[entry["name"]] = entry
    return by_name


def _tool_text(tool: dict | None, name: str) -> str:
    if not tool:
        return name.replace("_", " ").replace("-", " ")
    parts = [tool["name"].replace("_", " "), tool["description"]]
    parts += [p["name"].replace("_", " ") for p in tool["params"]]
    return " ".join(parts)


def infer_annotations(tool: dict | None, name: str) -> dict:
    """Draft hint values from danger/read/network words in the tool text.

    Conservative by construction: anything that smells destructive or
    state-changing never gets readOnlyHint, so the draft cannot itself
    trigger security.misleading-readonly.
    """
    text = _tool_text(tool, name)
    destructive = bool(_DESTRUCTIVE_WORDS.search(text))
    writes = destructive or bool(_WRITE_WORDS.search(text))
    read_only = not writes and bool(_READ_WORDS.search(text))
    return {
        "readOnlyHint": read_only,
        "destructiveHint": destructive,
        "idempotentHint": read_only,
        "openWorldHint": bool(_NETWORK_WORDS.search(text)),
    }


def _draft_description(tool: dict | None, name: str) -> str:
    existing = (tool or {}).get("description", "").strip()
    existing = _HIDDEN_CHARS.sub("", existing)
    human = _humanize(name)
    if existing and len(existing) >= 15 and not re.search(
            r"ignore (all )?(previous|prior|above)|you must|system prompt",
            existing, re.I):
        lead = existing.rstrip(".")
    elif human.lower() in ("tool", "run", "execute", "do", "action", "fn",
                           "func", "handler", "main", "process"):
        lead = "TODO: describe what this tool does in one sentence"
    else:
        lead = human
    params = (tool or {}).get("params") or []
    inputs = (f" Inputs: {', '.join(p['name'] for p in params)}."
              if params else "")
    return (f"{lead}. Use when you need to {human[:1].lower() + human[1:]};"
            f"{inputs} Returns the result; note any side effects here "
            f"(state changed, files touched, network calls) before shipping.")


def _param_names(findings: list[dict], tool: dict | None,
                 predicate=None) -> list[str]:
    names: list[str] = []
    for f in findings:
        m = _PARAM_IN_MESSAGE.search(f.get("message", ""))
        if m and m.group(1) not in names:
            names.append(m.group(1))
    if not names and tool:
        for p in tool["params"]:
            if predicate is None or predicate(p):
                names.append(p["name"])
    return names


def _infer_type(param: str) -> str:
    words = set(re.split(r"[_\-]", param.lower()))
    if words & {"limit", "count", "offset", "page", "size", "timeout",
                "port", "retries", "max", "min", "number", "index"}:
        return "integer"
    if words & {"enabled", "flag", "verbose", "recursive", "force",
                "dry", "include", "exclude"} or param.startswith(("is_", "has_")):
        return "boolean"
    if words & {"items", "list", "tags", "ids", "paths", "files"}:
        return "array"
    return "string"


def _example_and_snippet(codes: list[str], findings: list[dict],
                         tools: list[str], by_name: dict) -> tuple[str, dict | None]:
    """Draft one concrete example fix + copy-paste patch for an item."""
    name = tools[0] if tools else ""
    tool = by_name.get(name)
    code = codes[0] if codes else ""
    more = (f" Apply the same shape to the other {len(tools) - 1} tool(s): "
            f"{', '.join(tools[1:5])}{'...' if len(tools) > 5 else ''}."
            if len(tools) > 1 else "")

    if code in ("doc.no-description", "doc.short-description",
                "doc.duplicate-description", "doc.near-duplicate-description",
                "doc.bloated-description", "security.injection",
                "security.remote-code-execution", "security.unpinned-install"):
        draft = _draft_description(tool, name or "tool")
        note = ("Rewrite without instruction-steering language: " if
                code == "security.injection" else "Draft description: ")
        return (note + f'"{draft}"' + more,
                {"name": name, "description": draft} if name else None)

    if code == "doc.no-title":
        title = _humanize(name)
        return (f'Title for {name}: "{title}".' + more,
                {"name": name, "title": title} if name else None)

    if code in ("doc.no-instructions", "doc.short-instructions"):
        draft = ("This server provides tools for <domain>. Start with "
                 "<discovery tool> to see what exists, then <main tool> to "
                 "act. Tools are <read-only / state-changing>; limits: "
                 "<rate/size limits>.")
        return (f'Draft server instructions: "{draft}"',
                {"instructions": draft})

    if code in ("doc.undocumented-parameter", "doc.no-parameter-examples",
                "schema.untyped-parameter", "schema.enum-without-type",
                "security.credential-parameter",
                "security.unconstrained-command", "security.unconstrained-url",
                "security.unconstrained-string",
                "security.credential-default"):
        if code == "doc.undocumented-parameter":
            params = _param_names(findings, tool,
                                  lambda p: not p["description"])
        elif code == "schema.untyped-parameter":
            params = _param_names(findings, tool, lambda p: not p["type"])
        else:
            params = _param_names(findings, tool)
        param = params[0] if params else "<parameter>"
        known = next((p for p in (tool or {}).get("params", [])
                      if p["name"] == param), None)
        ptype = (known or {}).get("type") or _infer_type(param)
        patch: dict = {"type": ptype}
        if code == "doc.undocumented-parameter":
            patch["description"] = (f"TODO: what '{param}' means, its format "
                                    f"and allowed values, with an example.")
            example = (f"Describe '{param}' on {name or 'the tool'}: meaning, "
                       f"format, allowed values, one example.")
        elif code == "doc.no-parameter-examples":
            patch["examples"] = ["<typical value>"]
            example = (f"Add an 'examples' value to '{param}'"
                       f"{f' on {name}' if name else ''} showing the exact "
                       f"format agents should send.")
        elif code == "security.credential-parameter":
            patch["format"] = "password"
            example = (f"Mark '{param}' format: password so clients mask it; "
                       f"never log its value.")
        elif code == "security.credential-default":
            patch["description"] = "TODO: describe; use an obvious placeholder, never a real secret."
            example = (f"Remove the credential-shaped default/example from "
                       f"'{param}' and rotate that credential if it was real.")
        elif code.startswith("security.unconstrained"):
            if code == "security.unconstrained-url":
                patch.update({"format": "uri", "maxLength": 2048})
                example = (f"Constrain '{param}' (format: uri + maxLength) and "
                           f"block private/metadata addresses server-side (SSRF).")
            elif code == "security.unconstrained-command":
                patch["maxLength"] = 500
                example = (f"Constrain '{param}' (maxLength/pattern/enum), prefer "
                           f"structured arguments, and validate server-side.")
            else:
                patch["maxLength"] = 1000
                example = (f"Constrain '{param}' (pattern/enum/format/maxLength) "
                           f"and validate it server-side.")
        else:  # untyped / enum-without-type
            example = (f"Declare a type for '{param}' on {name or 'the tool'} "
                       f"(drafted as '{ptype}' from its name — confirm).")
        snippet = ({"name": name, "inputSchema": {"type": "object",
                    "properties": {param: patch}}} if name else None)
        return example + more, snippet

    if code in ("schema.no-annotations", "security.unannotated-capability",
                "security.annotation-coverage",
                "security.misleading-readonly",
                "security.contradictory-annotations",
                "security.misleading-openworld",
                "security.misleading-destructive",
                "security.all-open-world"):
        annotations = infer_annotations(tool, name or "tool")
        if code == "security.misleading-readonly":
            annotations["readOnlyHint"] = False
            annotations["destructiveHint"] = True
        elif code == "security.misleading-openworld":
            annotations["openWorldHint"] = True
        elif code == "security.misleading-destructive":
            annotations["destructiveHint"] = True
            annotations["readOnlyHint"] = False
        elif code == "security.all-open-world":
            annotations["openWorldHint"] = False
        example = (f"Annotations for {name or 'each tool'} inferred from its "
                   f"name/description — confirm each hint before shipping: "
                   f"{json.dumps(annotations)}." + more)
        return example, ({"name": name, "annotations": annotations}
                         if name else None)

    if code == "schema.missing-input-schema":
        props = {p["name"]: {"type": p["type"] or _infer_type(p["name"]),
                             "description": p["description"] or
                             f"TODO: describe '{p['name']}'."}
                 for p in (tool or {}).get("params", [])}
        snippet = {"name": name, "inputSchema": {
            "type": "object", "properties": props,
            "required": list(props), "additionalProperties": False}}
        return (f"Give {name or 'the tool'} an object inputSchema with typed, "
                f"described properties." + more, snippet if name else None)

    if code == "schema.no-required":
        required = [p["name"] for p in (tool or {}).get("params", [])][:1] \
            or ["<mandatory-parameter>"]
        return (f"List the mandatory parameters of {name or 'the tool'} in "
                f"'required' (draft shows the first parameter — adjust)." + more,
                {"name": name, "inputSchema": {"type": "object",
                 "required": required}} if name else None)

    if code == "schema.additional-properties":
        return (f"Set additionalProperties: false on {name or 'the tool'} so "
                f"hallucinated parameters are rejected." + more,
                {"name": name, "inputSchema": {"type": "object",
                 "additionalProperties": False}} if name else None)

    if code in ("schema.no-output-schema", "schema.empty-output-schema"):
        snippet = {"name": name, "outputSchema": {"type": "object",
                   "properties": {"result": {"type": "string",
                    "description": "TODO: the structured result fields."}}}}
        return (f"Describe {name or 'the tool'}'s result shape in "
                f"outputSchema properties." + more,
                snippet if name else None)

    if code == "security.hidden-characters":
        clean = _HIDDEN_CHARS.sub("", name)
        draft = _draft_description(tool, clean or name or "tool")
        return (f"Strip invisible/bidi characters; cleaned name '{clean}' and "
                f'a plain description: "{draft}".',
                {"name": clean, "description": draft} if clean else None)

    if code in ("spec.bad-tool-name", "spec.duplicate-tool-names",
                "spec.confusable-tool-names", "spec.mixed-naming"):
        suggestion = re.sub(r"[^a-z0-9]+", "_",
                            _humanize(name).lower()).strip("_") or "specific_tool_name"
        if suggestion == name or suggestion in (
                "tool", "run", "execute", "do", "action", "fn", "func",
                "handler", "main", "process"):
            suggestion = f"{suggestion}_specific_task"
        return (f"Rename '{name}' to a specific snake_case name, e.g. "
                f"'{suggestion}' (a verb + object agents can tell apart)." + more,
                {"name": suggestion} if name else None)

    # Generic fallback: the fix text itself, aimed at the named tools.
    fix = findings[0].get("fix", "") if findings else ""
    where = f" Start with {name}." if name else ""
    return (fix + where + more).strip(), None


def _normalize_report(report) -> tuple[dict, list[dict]]:
    """(meta, findings) from a Report object or a check --json dict."""
    if isinstance(report, dict):
        server = report.get("server") or {}
        meta = {"name": server.get("name", "(unnamed)"),
                "version": server.get("version", ""),
                "score": int(report.get("score", 0)),
                "grade": report.get("grade", "")}
        findings = [dict(f) for f in report.get("findings") or []
                    if isinstance(f, dict)]
        if not findings:  # suggestions-only dict: synthesize pseudo-findings
            for s in report.get("suggestions") or []:
                findings.append({
                    "severity": "warning", "category": "", "tool":
                    (s.get("tools") or [""])[0], "message": "",
                    "code": (s.get("codes") or [""])[0],
                    "points": s.get("points", 0), "fix": s.get("fix", ""),
                    "_count": s.get("count", 1),
                    "_tools": list(s.get("tools") or []),
                    "_codes": list(s.get("codes") or [])})
        return meta, findings
    meta = {"name": getattr(report, "server_name", "(unnamed)"),
            "version": getattr(report, "server_version", ""),
            "score": int(report.score), "grade": report.grade}
    findings = [{"severity": f.severity, "category": f.category,
                 "tool": f.tool, "message": f.message, "code": f.code,
                 "points": f.points, "fix": f.fix}
                for f in report.findings]
    return meta, findings


def build_plan(report, tools=None) -> dict:
    """Build the Now/Next/Later action plan for a report.

    ``report`` is a checker.Report or a ``check --json`` dict; ``tools``
    optionally overrides the tool list used to draft examples (raw
    tools/list entries or a Report tools snapshot). Without it, a live
    Report's snapshot (or a dict's ``tools`` key, if present) is used.
    """
    meta, findings = _normalize_report(report)
    if tools is None:
        tools = getattr(report, "tools_snapshot", None)
        if tools is None and isinstance(report, dict):
            tools = report.get("tools")
    by_name = _normalize_tools(tools)

    groups: dict[str, dict] = {}
    for f in findings:
        if not f.get("fix"):
            continue
        g = groups.setdefault(f["fix"], {
            "title": f["fix"], "points": 0.0, "count": 0, "tools": [],
            "codes": [], "severities": [], "_findings": [], "_seen": set()})
        g["points"] += float(f.get("points") or 0)
        g["count"] += int(f.get("_count", 1))
        g["_findings"].append(f)
        for tool in f.get("_tools") or ([f["tool"]] if f.get("tool") else []):
            if ("t", tool) not in g["_seen"]:
                g["_seen"].add(("t", tool))
                g["tools"].append(tool)
        for code in f.get("_codes") or ([f["code"]] if f.get("code") else []):
            if ("c", code) not in g["_seen"]:
                g["_seen"].add(("c", code))
                g["codes"].append(code)
        if f.get("severity") and f["severity"] not in g["severities"]:
            g["severities"].append(f["severity"])

    buckets: dict[str, list[dict]] = {"now": [], "next": [], "later": []}
    for g in groups.values():
        g.pop("_seen", None)
        findings_for_item = g.pop("_findings")
        g["points"] = round(g["points"], 2)
        g["effort_minutes"] = _effort_minutes(g["codes"], g["count"])
        g["example"], g["snippet"] = _example_and_snippet(
            g["codes"], findings_for_item, g["tools"], by_name)
        if ("error" in g["severities"]
                or any(c.startswith("security.") for c in g["codes"])
                or g["points"] >= 2):
            bucket = "now"
        elif g["points"] > 0:
            bucket = "next"
        else:
            bucket = "later"
        g["group"] = bucket
        buckets[bucket].append(g)

    plan_groups = []
    projected = float(meta["score"])
    for key, label in (("now", "Now"), ("next", "Next"), ("later", "Later")):
        items = sorted(buckets[key],
                       key=lambda g: (-g["points"], -g["count"], g["title"]))
        points = round(sum(g["points"] for g in items), 2)
        projected = min(100.0, projected + points)
        plan_groups.append({
            "name": key, "label": label, "points": points,
            "effort_minutes": sum(g["effort_minutes"] for g in items),
            "projected_score": round(projected),
            "items": items,
        })

    return {
        "planVersion": "1",
        "server": {"name": meta["name"], "version": meta["version"]},
        "score": meta["score"],
        "grade": meta["grade"],
        "projected_score": plan_groups[-1]["projected_score"],
        "total_effort_minutes": sum(g["effort_minutes"] for g in plan_groups),
        "groups": plan_groups,
    }


def _fmt_points(points: float, group: bool = False) -> str:
    if points > 0 or group:
        return f"+~{points:g} pts"
    return "polish"


def _fmt_effort(minutes: int) -> str:
    if minutes < 60:
        return f"~{minutes} min"
    hours, mins = divmod(minutes, 60)
    return f"~{hours}h" + (f" {mins}m" if mins else "")


def render_plan_text(plan: dict) -> str:
    server = plan["server"]
    lines = [f"MCP Score plan — {server['name']} {server['version']}".rstrip(),
             f"score now: {plan['score']}/100 (grade {plan['grade']}) · "
             f"projected after all groups: {plan['projected_score']}/100 · "
             f"total effort {_fmt_effort(plan['total_effort_minutes'])}"]
    if not any(g["items"] for g in plan["groups"]):
        lines += ["", "Nothing to fix — no findings with a known fix. 🎉"]
        return "\n".join(lines)
    for group in plan["groups"]:
        lines += ["", f"{group['label']} — {_fmt_points(group['points'], group=True)}, "
                      f"{_fmt_effort(group['effort_minutes'])}, "
                      f"projected score after: {group['projected_score']}/100"]
        if not group["items"]:
            lines.append("  (nothing here)")
        for item in group["items"]:
            tools = (f" [{', '.join(item['tools'][:4])}"
                     f"{'…' if len(item['tools']) > 4 else ''}]"
                     if item["tools"] else "")
            lines.append(f"  - [ ] {item['title']} "
                         f"({_fmt_points(item['points'])}, "
                         f"{_fmt_effort(item['effort_minutes'])}, "
                         f"{item['count']} finding(s)){tools}")
            if item["example"]:
                lines.append(f"        example: {item['example']}")
            if item["snippet"]:
                for line in json.dumps(item["snippet"], indent=2,
                                       ensure_ascii=False).splitlines():
                    lines.append(f"        {line}")
    return "\n".join(lines)


def render_plan_markdown(plan: dict) -> str:
    server = plan["server"]
    lines = [f"## MCP Score plan: {plan['score']}/100 (grade {plan['grade']})"
             f" → projected {plan['projected_score']}/100", "",
             f"**{server['name']}** {server['version']} · total effort "
             f"{_fmt_effort(plan['total_effort_minutes'])}".rstrip(), ""]
    if not any(g["items"] for g in plan["groups"]):
        lines.append("Nothing to fix — no findings with a known fix. 🎉")
        return "\n".join(lines) + "\n"
    for group in plan["groups"]:
        lines += [f"### {group['label']} — {_fmt_points(group['points'], group=True)}, "
                  f"{_fmt_effort(group['effort_minutes'])}, projected score "
                  f"after: {group['projected_score']}/100", ""]
        if not group["items"]:
            lines += ["_Nothing here._", ""]
        for item in group["items"]:
            tools = (f" (`{'`, `'.join(item['tools'][:4])}`"
                     f"{'…' if len(item['tools']) > 4 else ''})"
                     if item["tools"] else "")
            lines.append(f"- [ ] {item['title']} "
                         f"({_fmt_points(item['points'])}, "
                         f"{_fmt_effort(item['effort_minutes'])}, "
                         f"{item['count']} finding(s)){tools}")
            if item["example"]:
                lines.append(f"  - example: {item['example']}")
            if item["snippet"]:
                lines += ["  ```json",
                          json.dumps(item["snippet"], indent=2,
                                     ensure_ascii=False),
                          "  ```"]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"
