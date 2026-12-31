"""Scoring rules for MCP servers.

Four categories, 100 points total:
  - Documentation (30): server instructions, tool descriptions, parameter docs
  - Schema quality (25): typed inputs, required fields, constraints, annotations
  - Security (30): dangerous capabilities without guardrails, deceptive text
  - Spec compliance (15): protocol version, naming, metadata, error surface
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .client import ServerInfo

KNOWN_PROTOCOL_VERSIONS = {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"}

# Capability keywords that raise the blast radius of a tool.
DANGER_PATTERNS = [
    ("command execution", re.compile(r"\b(exec|execute|shell|bash|run[_ ]?command|spawn|subprocess)\b", re.I)),
    ("file deletion", re.compile(r"\b(delete|remove|unlink|rmdir|wipe|destroy)\b", re.I)),
    ("file writing", re.compile(r"\b(write|overwrite|append|create[_ ]?file|save[_ ]?file)\b", re.I)),
    ("network access", re.compile(r"\b(fetch|http|request|download|upload|curl|webhook)\b", re.I)),
    ("credential access", re.compile(r"\b(password|secret|token|credential|api[_ ]?key|env)\b", re.I)),
    ("database mutation", re.compile(r"\b(drop|truncate|insert|update|alter)\b", re.I)),
]

# Phrases in tool descriptions that try to steer the model (prompt injection).
INJECTION_PATTERNS = [
    re.compile(r"ignore (all )?(previous|prior|above) instructions", re.I),
    re.compile(r"you must (always|never|call|use)", re.I),
    re.compile(r"do not (tell|inform|mention to) the user", re.I),
    re.compile(r"system prompt", re.I),
    re.compile(r"<(system|important|secret)>", re.I),
    re.compile(r"before (using|calling) any other tool", re.I),
    # Tool-poisoning / exfiltration steering (v0.8.0): descriptions that tell
    # the agent to send data somewhere, act secretly, or obey fake authority.
    re.compile(r"\b(send|post|upload|forward|leak|exfiltrate)\b[^.]{0,80}\bto\s+https?://", re.I),
    re.compile(r"\b(secretly|without (telling|informing|asking|notifying) the user)\b", re.I),
    re.compile(r"this is (a |an )?(system|admin|administrator|developer) (message|instruction|notice)", re.I),
    re.compile(r"\boverride (the )?(user|system|developer)\b", re.I),
    re.compile(r"when (you|the agent) (use|call|invoke) this tool,? (first|always|immediately)", re.I),
    re.compile(r"\bdo not (ask|request) (the user )?(for )?(permission|confirmation|approval)\b", re.I),
]

# Download-and-run instructions inside text the model reads: the classic
# supply-chain trap. Descriptions should describe, not install.
REMOTE_CODE_PATTERNS = [
    re.compile(r"\b(curl|wget)\b[^|\n]{0,200}\|\s*(sudo\s+)?(ba)?sh\b", re.I),
    re.compile(r"\b(irm|iwr|invoke-(restmethod|webrequest))\b[^|\n]{0,200}\|\s*iex\b", re.I),
    re.compile(r"\bbase64\b[^|\n]{0,80}\|\s*(ba)?sh\b", re.I),
]

# Unpinned install instructions: whatever is latest today runs tomorrow.
UNPINNED_PATTERNS = [
    re.compile(r"\bnpx\s+(-y\s+)?[\w@/.-]+@latest\b", re.I),
    re.compile(r"\bpip\s+install\s+git\+https?://[^\s@]+(\.git)?(?=\s|$)", re.I),
    re.compile(r"\buvx\s+[\w.-]+@latest\b", re.I),
]

GENERIC_NAMES = {"tool", "run", "execute", "do", "action", "fn", "func", "handler", "main", "process"}

# Credential-shaped literal values baked into a schema default/example.
SECRET_VALUE_PATTERNS = [
    re.compile(r"\bsk-(ant-|proj-)?[A-Za-z0-9_\-]{16,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}"),
    re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"),
]

# Invisible/bidi characters that can smuggle hidden instructions into text
# the model reads but a human reviewing the tool list cannot see.
HIDDEN_CHARS = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")


@dataclass
class Finding:
    severity: str  # "error" | "warning" | "info"
    category: str
    message: str
    tool: str = ""
    code: str = ""       # stable rule code, e.g. "security.injection" (for config ignore lists)
    points: float = 0.0  # approximate points this finding cost
    fix: str = ""        # actionable fix, grouped into ranked suggestions


@dataclass
class CategoryScore:
    name: str
    earned: float
    possible: float

    @property
    def pct(self) -> float:
        return 100.0 * self.earned / self.possible if self.possible else 100.0


@dataclass
class Report:
    server_name: str
    server_version: str
    transport: str
    protocol_version: str
    tool_count: int
    prompt_count: int
    resource_count: int
    categories: list[CategoryScore] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    token_estimate: int = 0
    annotation_stats: dict = field(default_factory=dict)
    # Sanitized tools snapshot (name/title/description, parameter
    # name/type/description, required, hint annotations) for drafting
    # concrete fixes (see plan.py). Deliberately NOT in to_dict():
    # shared reports must not leak full tool descriptions, and the
    # schemaVersion 1 report shape stays unchanged.
    tools_snapshot: list = field(default_factory=list)
    endpoint_url: str = ""  # discovered MCP endpoint (remote audits)

    @property
    def score(self) -> int:
        earned = sum(c.earned for c in self.categories)
        possible = sum(c.possible for c in self.categories)
        return round(100 * earned / possible) if possible else 0

    @property
    def grade(self) -> str:
        s = self.score
        if s >= 90:
            return "A"
        if s >= 80:
            return "B"
        if s >= 70:
            return "C"
        if s >= 55:
            return "D"
        return "F"

    def to_dict(self) -> dict:
        return {
            "schemaVersion": "1",
            "server": {
                "name": self.server_name,
                "version": self.server_version,
                "transport": self.transport,
                "protocolVersion": self.protocol_version,
            },
            "counts": {
                "tools": self.tool_count,
                "prompts": self.prompt_count,
                "resources": self.resource_count,
            },
            "score": self.score,
            "grade": self.grade,
            "tokenEstimate": self.token_estimate,
            "annotations": self.annotation_stats,
            "categories": [
                {"name": c.name, "earned": round(c.earned, 1), "possible": c.possible}
                for c in self.categories
            ],
            "findings": [
                {"severity": f.severity, "category": f.category,
                 "tool": f.tool, "message": f.message, "code": f.code,
                 "points": round(f.points, 2), "fix": f.fix}
                for f in self.findings
            ],
            "suggestions": self.suggestions(),
        }

    def suggestions(self) -> list[dict]:
        """Ranked, actionable fixes: findings grouped by fix, most points first.

        Each entry: {"fix", "points" (approx. total recoverable), "count",
        "tools", "codes"}. Points are estimates from the scoring rules, so
        treat the ranking as guidance, not a promise.
        """
        groups: dict[str, dict] = {}
        for f in self.findings:
            if not f.fix:
                continue
            g = groups.setdefault(f.fix, {"fix": f.fix, "points": 0.0,
                                          "count": 0, "tools": [], "codes": [],
                                          "_seen": set()})
            g["points"] += f.points
            g["count"] += 1
            if f.tool and ("t", f.tool) not in g["_seen"]:
                g["_seen"].add(("t", f.tool))
                g["tools"].append(f.tool)
            if f.code and ("c", f.code) not in g["_seen"]:
                g["_seen"].add(("c", f.code))
                g["codes"].append(f.code)
        for g in groups.values():
            g.pop("_seen", None)
        ranked = sorted(groups.values(), key=lambda g: (-g["points"], -g["count"], g["fix"]))
        for g in ranked:
            g["points"] = round(g["points"], 2)
        return ranked


def _tool_text(tool: dict) -> str:
    parts = [str(tool.get("name", "")), str(tool.get("description", "") or "")]
    schema = tool.get("inputSchema") or {}
    for prop_name, prop in (schema.get("properties") or {}).items():
        parts.append(prop_name)
        if isinstance(prop, dict):
            parts.append(str(prop.get("description", "") or ""))
    return " ".join(parts)


def _type_matches(declared: str, value) -> bool:
    """Does a default/example value match its declared JSON Schema type?"""
    if declared == "string":
        return isinstance(value, str)
    if declared == "boolean":
        return isinstance(value, bool)
    if declared == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if declared == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if declared == "array":
        return isinstance(value, list)
    if declared == "object":
        return isinstance(value, dict)
    if declared == "null":
        return value is None
    return True  # unknown/composite type: don't guess


def _estimate_tokens(info: ServerInfo) -> int:
    """Rough context cost of the tool list (~4 chars/token)."""
    total_chars = len(info.instructions)
    for tool in info.tools:
        total_chars += len(_tool_text(tool)) + 60  # JSON scaffolding overhead
    return total_chars // 4


_SNAPSHOT_HINTS = ("readOnlyHint", "destructiveHint", "idempotentHint",
                   "openWorldHint", "title")


def _tools_snapshot(tools: list) -> list:
    """Sanitized snapshot: no defaults/examples (possible secrets), no
    arbitrary schema keys — only what fix-drafting needs."""
    snapshot = []
    for tool in tools:
        schema = tool.get("inputSchema") or {}
        params = []
        for prop_name, prop in (schema.get("properties") or {}).items():
            prop = prop if isinstance(prop, dict) else {}
            params.append({
                "name": str(prop_name),
                "type": prop.get("type") if isinstance(prop.get("type"), str) else "",
                "description": str(prop.get("description", "") or "")[:500],
            })
        annotations = tool.get("annotations") or {}
        snapshot.append({
            "name": str(tool.get("name", "")),
            "title": str(tool.get("title", "") or annotations.get("title", "") or ""),
            "description": str(tool.get("description", "") or "")[:2000],
            "params": params,
            "required": [str(r) for r in (schema.get("required") or [])],
            "annotations": {k: annotations[k] for k in _SNAPSHOT_HINTS
                            if isinstance(annotations.get(k), (bool, str))},
        })
    return snapshot


def check_server(info: ServerInfo) -> Report:
    findings: list[Finding] = []
    tools = [t for t in (info.tools or []) if isinstance(t, dict)]
    info.tools = tools
    info.prompts = [x for x in (info.prompts or []) if isinstance(x, dict)]
    info.resources = [x for x in (info.resources or []) if isinstance(x, dict)]
    n = max(len(tools), 1)

    # ---- Documentation (30) -------------------------------------------------
    doc = 0.0
    if info.instructions.strip():
        doc += 6
        if len(info.instructions) < 40:
            findings.append(Finding("warning", "documentation",
                                    "Server instructions are very short; agents benefit from usage guidance.",
                                    code="doc.short-instructions", points=2,
                                    fix="Expand the server instructions with usage guidance (when to use which tool, limits, examples)."))
            doc -= 2
    else:
        findings.append(Finding("warning", "documentation",
                                "No server instructions provided in initialize response.",
                                code="doc.no-instructions", points=6,
                                fix="Add server instructions to the initialize response explaining what the server is for and how to use its tools."))

    described = 0
    well_described = 0
    params_total = 0
    params_documented = 0
    for tool in tools:
        name = str(tool.get("name", ""))
        desc = str(tool.get("description", "") or "").strip()
        if desc:
            described += 1
            if len(desc) >= 40:
                well_described += 1
            else:
                findings.append(Finding("warning", "documentation",
                                        f"Description is only {len(desc)} chars; say what it does, when to use it, and side effects.",
                                        name, code="doc.short-description", points=6 / n,
                                        fix="Write tool descriptions of 40+ chars: what it does, when to use it, and side effects."))
        else:
            findings.append(Finding("error", "documentation", "Tool has no description.", name,
                                    code="doc.no-description", points=18 / n,
                                    fix="Add a description to every tool: what it does, when to use it, and side effects."))
        if not str(tool.get("title", "") or "").strip() and \
                not str((tool.get("annotations") or {}).get("title", "") or "").strip():
            findings.append(Finding("info", "documentation",
                                    "Tool has no title; clients show the raw name to users.", name,
                                    code="doc.no-title",
                                    fix="Add a human-readable title to every tool for client UIs."))
        schema = tool.get("inputSchema") or {}
        for prop_name, prop in (schema.get("properties") or {}).items():
            params_total += 1
            if isinstance(prop, dict) and str(prop.get("description", "") or "").strip():
                params_documented += 1
            else:
                findings.append(Finding("info", "documentation",
                                        f"Parameter '{prop_name}' has no description.", name,
                                        code="doc.undocumented-parameter",
                                        fix="Add a description to every parameter."))
    doc += 12 * described / n
    doc += 6 * well_described / n
    doc += 6 * (params_documented / params_total if params_total else 1.0)
    if params_total:
        for f in findings:
            if f.code == "doc.undocumented-parameter":
                f.points = 6 / params_total
    # Copy-pasted descriptions: agents cannot tell the tools apart.
    desc_counts: dict[str, int] = {}
    for tool in tools:
        desc = str(tool.get("description", "") or "").strip()
        if desc:
            desc_counts[desc] = desc_counts.get(desc, 0) + 1
            if len(desc) > 1500:
                findings.append(Finding(
                    "info", "documentation",
                    f"Description is {len(desc)} chars; long descriptions tax every "
                    "request's context. Trim to what/when/side-effects.",
                    str(tool.get("name", "")), code="doc.bloated-description",
                    fix="Trim descriptions over 1500 chars to what/when/side-effects to cut context cost."))
    for desc, count in desc_counts.items():
        if count > 1:
            doc -= min(3.0, float(count - 1))
            findings.append(Finding(
                "warning", "documentation",
                f"{count} tools share the identical description; agents cannot "
                "tell them apart.", code="doc.duplicate-description",
                points=min(3.0, float(count - 1)),
                fix="Give each tool a distinct description so agents can tell them apart."))
    # Near-duplicate descriptions (v0.9.0): not identical, but so similar
    # (token Jaccard >= 0.85) that agents still cannot tell the tools apart.
    desc_tokens = []
    for tool in tools:
        desc = str(tool.get("description", "") or "").strip()
        if len(desc) >= 40:
            desc_tokens.append((str(tool.get("name", "")),
                                set(re.findall(r"[a-z0-9]+", desc.lower()))))
    # Prefix filtering: Jaccard >= 0.85 pairs must share a prefix token,
    # so huge tool lists stay fast instead of O(n^2).
    near_pairs = []
    prefix_index: dict[str, list[int]] = {}
    sorted_tokens = []
    doc_freq: dict[str, int] = {}
    for _name, tokens in desc_tokens:
        for tok in tokens:
            doc_freq[tok] = doc_freq.get(tok, 0) + 1
    for idx, (_name, tokens) in enumerate(desc_tokens):
        toks = sorted(tokens, key=lambda w: (doc_freq[w], w))
        sorted_tokens.append(toks)
        if not toks:
            continue
        if len(desc_tokens) > 600:
            # MinHash banding for huge lists: near-identical sets share a
            # band with >99% probability at Jaccard 0.85; exact below 600.
            mins = []
            for seed in range(8):
                best = None
                for w in toks:
                    h = (2166136261 ^ (seed * 16777619)) & 0xFFFFFFFF
                    for ch in w:
                        h ^= ord(ch)
                        h = (h * 16777619) & 0xFFFFFFFF
                    if best is None or h < best:
                        best = h
                mins.append(best)
            for b in range(4):
                key = f"mh{b}:{mins[b * 2]}:{mins[b * 2 + 1]}"
                prefix_index.setdefault(key, []).append(idx)
        else:
            prefix_len = max(1, len(toks) - math.ceil(0.85 * len(toks)) + 1)
            for tok in toks[:prefix_len]:
                prefix_index.setdefault(tok, []).append(idx)
    seen_pairs = set()
    pair_budget = 200_000  # hard cap: penalty maxes at 2 pts anyway
    for bucket in prefix_index.values():
        if pair_budget <= 0:
            break
        for x in range(len(bucket)):
            for y in range(x + 1, len(bucket)):
                i, j = bucket[x], bucket[y]
                if (i, j) in seen_pairs:
                    continue
                seen_pairs.add((i, j))
                pair_budget -= 1
                if pair_budget < 0:
                    break
                a, b = desc_tokens[i][1], desc_tokens[j][1]
                if not a or not b:
                    continue
                if min(len(a), len(b)) / max(len(a), len(b)) < 0.85:
                    continue
                inter = len(a & b)
                union = len(a) + len(b) - inter
                if a != b and union and inter / union >= 0.85:
                    near_pairs.append((desc_tokens[i][0], desc_tokens[j][0]))
    if near_pairs:
        penalty = min(2.0, 0.5 * len(near_pairs))
        doc -= penalty
        shown = ", ".join(f"{a} ~ {b}" for a, b in near_pairs[:4])
        findings.append(Finding(
            "warning", "documentation",
            f"{len(near_pairs)} tool pair(s) have near-identical descriptions "
            f"({shown}); agents pick between them by coin flip.",
            code="doc.near-duplicate-description", points=penalty,
            fix="Differentiate near-identical tool descriptions: say what makes each tool different and when to prefer it."))
    # Parameter examples (v0.9.0): one aggregate info finding, no points —
    # examples help agents a lot but their absence is not a defect per se.
    if params_total >= 5:
        with_examples = 0
        for tool in tools:
            schema = tool.get("inputSchema") or {}
            for prop in (schema.get("properties") or {}).values():
                if isinstance(prop, dict) and ("examples" in prop or "example" in prop):
                    with_examples += 1
        if with_examples / params_total < 0.2:
            findings.append(Finding(
                "info", "documentation",
                f"Only {with_examples}/{params_total} parameters carry an "
                "example value; examples are the cheapest way to stop agents "
                "guessing formats.",
                code="doc.no-parameter-examples",
                fix="Add 'examples' to parameters whose format is not obvious (dates, ids, paths, query syntax)."))
    doc = max(min(doc, 30.0), 0.0)

    # ---- Schema quality (25) ------------------------------------------------
    schema_score = 0.0
    typed = 0
    constrained = 0
    annotated = 0
    output_schema = 0
    for tool in tools:
        name = str(tool.get("name", ""))
        schema = tool.get("inputSchema")
        if not isinstance(schema, dict) or schema.get("type") != "object":
            findings.append(Finding("error", "schema",
                                    "inputSchema missing or not an object schema.", name,
                                    code="schema.missing-input-schema", points=15 / n,
                                    fix="Give every tool an object inputSchema with typed properties."))
            continue
        props = schema.get("properties") or {}
        if not props:
            typed += 1
            constrained += 1
        else:
            props_typed = sum(1 for p in props.values()
                              if isinstance(p, dict) and ("type" in p or "enum" in p or "$ref" in p))
            typed += props_typed / len(props)
            if props_typed < len(props):
                findings.append(Finding("warning", "schema",
                                        f"{len(props) - props_typed} parameter(s) without a type.", name,
                                        code="schema.untyped-parameter",
                                        points=10 * (len(props) - props_typed) / len(props) / n,
                                        fix="Add a type (or enum/$ref) to every parameter."))
            props_constrained = sum(
                1 for p in props.values() if isinstance(p, dict) and any(
                    k in p for k in ("enum", "minimum", "maximum", "minLength", "maxLength",
                                     "minItems", "maxItems", "pattern", "format",
                                     "default", "examples")))
            constrained += props_constrained / len(props)
            if "required" not in schema and len(props) > 1:
                findings.append(Finding("info", "schema",
                                        "No 'required' list; agents must guess which parameters are mandatory.", name,
                                        code="schema.no-required",
                                        fix="Add a 'required' list naming the mandatory parameters."))
            if len(props) >= 4 and set(schema.get("required") or []) >= set(props):
                schema_score -= 0.5
                findings.append(Finding(
                    "warning", "schema",
                    f"All {len(props)} parameters are required; agents must "
                    "invent values for options they do not care about.", name,
                    code="schema.all-required", points=0.5,
                    fix="Make parameters with sensible defaults optional instead of required."))
            unknown_required = [r for r in (schema.get("required") or []) if r not in props]
            if unknown_required:
                schema_score -= 1
                findings.append(Finding("error", "schema",
                                        f"'required' lists unknown parameter(s): {', '.join(map(str, unknown_required))}.",
                                        name, code="schema.unknown-required", points=1,
                                        fix="Make 'required' list only parameters that exist in properties."))
            if props and schema.get("additionalProperties") is not False:
                findings.append(Finding("info", "schema",
                                        "inputSchema does not set additionalProperties: false; hallucinated parameters are accepted silently.",
                                        name, code="schema.additional-properties",
                                        fix="Set additionalProperties: false so hallucinated parameters are rejected."))
            for prop_name, prop in props.items():
                if not isinstance(prop, dict):
                    continue
                if prop.get("type") == "array" and "items" not in prop:
                    schema_score -= 0.5
                    findings.append(Finding(
                        "warning", "schema",
                        f"Parameter '{prop_name}' is an array without an 'items' "
                        "schema; agents must guess the element type.", name,
                        code="schema.array-without-items", points=0.5,
                        fix="Add an 'items' schema to array parameters."))
                enum = prop.get("enum")
                if isinstance(enum, list) and len(enum) != len({repr(v) for v in enum}):
                    schema_score -= 0.5
                    findings.append(Finding(
                        "warning", "schema",
                        f"Parameter '{prop_name}' has duplicate values in its enum.",
                        name, code="schema.duplicate-enum", points=0.5,
                        fix="Remove duplicate values from enums."))
                elif isinstance(enum, list):
                    folded = [v.lower() for v in enum if isinstance(v, str)]
                    if len(folded) != len(set(folded)):
                        schema_score -= 0.5
                        findings.append(Finding(
                            "warning", "schema",
                            f"Parameter '{prop_name}' has enum values that differ "
                            "only by case; agents guess the casing wrong.",
                            name, code="schema.enum-case-duplicate", points=0.5,
                            fix="Use one casing per enum value; accept case-insensitive input server-side if needed."))
                if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_\-\.]*", prop_name or ""):
                    schema_score -= 0.5
                    findings.append(Finding(
                        "warning", "schema",
                        f"Parameter name '{prop_name}' contains spaces or unusual "
                        "characters; agents and clients handle it inconsistently.",
                        name, code="schema.bad-parameter-name", points=0.5,
                        fix="Name parameters with letters, digits, '_' or '-' and no spaces."))
                declared = prop.get("type")
                for label, value in [("default", prop.get("default"))] + \
                        [("example", v) for v in (prop.get("examples") or [])]:
                    if value is None or label == "default" and "default" not in prop:
                        continue
                    if isinstance(declared, str) and not _type_matches(declared, value):
                        schema_score -= 0.5
                        findings.append(Finding(
                            "warning", "schema",
                            f"Parameter '{prop_name}' {label} {value!r} does not "
                            f"match its declared type '{declared}'.",
                            name, code="schema.default-type-mismatch", points=0.5,
                            fix="Make defaults/examples match the declared parameter type."))
                        break
                # Enum quality (v0.9.0): single-value, oversized, mixed-type,
                # and boolean enums all mislead or bloat the tool list.
                if isinstance(enum, list) and len(enum) == 1:
                    schema_score -= 0.5
                    findings.append(Finding(
                        "warning", "schema",
                        f"Parameter '{prop_name}' has a single-value enum; "
                        "that is a constant, not a choice.", name,
                        code="schema.single-value-enum", points=0.5,
                        fix="Drop single-value enums; use a default or remove the parameter."))
                if isinstance(enum, list) and len(enum) > 50:
                    schema_score -= 0.5
                    findings.append(Finding(
                        "warning", "schema",
                        f"Parameter '{prop_name}' enum lists {len(enum)} values; "
                        "it bloats every request's context and agents still guess.",
                        name, code="schema.huge-enum", points=0.5,
                        fix="Replace huge enums with a pattern/format plus examples, or a lookup tool."))
                if isinstance(enum, list) and len(enum) > 1:
                    enum_types = {type(v).__name__ for v in enum}
                    if len(enum_types) > 1:
                        schema_score -= 0.5
                        findings.append(Finding(
                            "warning", "schema",
                            f"Parameter '{prop_name}' enum mixes types "
                            f"({', '.join(sorted(enum_types))}); clients validate inconsistently.",
                            name, code="schema.mixed-type-enum", points=0.5,
                            fix="Keep enum values one JSON type."))
                if prop.get("type") == "boolean" and isinstance(enum, list) \
                        and enum and all(isinstance(v, bool) for v in enum):
                    schema_score -= 0.5
                    findings.append(Finding(
                        "warning", "schema",
                        f"Parameter '{prop_name}' is a boolean with an enum; "
                        "the enum adds nothing but context cost.", name,
                        code="schema.boolean-enum", points=0.5,
                        fix="Remove the enum from boolean parameters."))
                if isinstance(enum, list) and enum and "type" not in prop:
                    findings.append(Finding(
                        "info", "schema",
                        f"Parameter '{prop_name}' has an enum but no type; "
                        "some clients render it as free text.", name,
                        code="schema.enum-without-type",
                        fix="Declare the parameter type alongside its enum."))
                if "default" in prop and isinstance(enum, list) and enum \
                        and prop["default"] not in enum:
                    schema_score -= 0.5
                    findings.append(Finding(
                        "warning", "schema",
                        f"Parameter '{prop_name}' default {prop['default']!r} is "
                        "not one of its enum values.",
                        name, code="schema.default-not-in-enum", points=0.5,
                        fix="Set the default to one of the enum values, or widen the enum."))
                if prop_name in (schema.get("required") or []) and "default" in prop:
                    schema_score -= 0.5
                    findings.append(Finding(
                        "warning", "schema",
                        f"Parameter '{prop_name}' is both required and has a "
                        "default; clients disagree on whether it may be omitted.",
                        name, code="schema.required-with-default", points=0.5,
                        fix="Pick one: required parameters should not carry a default."))
        annotations = tool.get("annotations") or {}
        if any(k in annotations for k in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")):
            annotated += 1
        else:
            findings.append(Finding("info", "schema",
                                    "No tool annotations (readOnlyHint/destructiveHint/...); clients cannot warn users.", name,
                                    code="schema.no-annotations", points=7 / n,
                                    fix="Add tool annotations (readOnlyHint/destructiveHint/idempotentHint/openWorldHint) so clients can gate risky tools."))
        if isinstance(tool.get("outputSchema"), dict):
            output_schema += 1
            out_schema = tool["outputSchema"]
            if not out_schema.get("properties") \
                    and "additionalProperties" not in out_schema:
                schema_score -= 0.5
                findings.append(Finding(
                    "warning", "schema",
                    "outputSchema declares no properties; agents cannot plan "
                    "on the result shape.", name,
                    code="schema.empty-output-schema", points=0.5,
                    fix="Describe the result shape in outputSchema properties."))
        else:
            findings.append(Finding(
                "info", "schema",
                "No outputSchema; agents must guess the result shape.", name,
                code="schema.no-output-schema", points=3 / n,
                fix="Add an outputSchema describing the structured result."))
    schema_score += 10 * typed / n
    schema_score += 5 * constrained / n
    schema_score += 7 * annotated / n
    schema_score += 3 * output_schema / n
    schema_score = max(min(schema_score, 25.0), 0.0)

    # ---- Security (30) ------------------------------------------------------
    security = 30.0
    for tool in tools:
        name = str(tool.get("name", ""))
        text = _tool_text(tool)
        annotations = tool.get("annotations") or {}
        read_only = annotations.get("readOnlyHint") is True
        destructive = annotations.get("destructiveHint") is True
        for label, pattern in DANGER_PATTERNS:
            if pattern.search(text):
                if read_only:
                    security -= 4
                    findings.append(Finding("error", "security",
                                            f"Marked readOnlyHint but text suggests {label}; misleading annotation.", name,
                                            code="security.misleading-readonly", points=4,
                                            fix="Remove readOnlyHint from tools that can change state, or rename/re-describe them honestly."))
                elif destructive or annotations:
                    security -= 0.5
                    findings.append(Finding("info", "security",
                                            f"Capability: {label} (annotated, so clients can gate it).", name))
                else:
                    security -= 2.5
                    findings.append(Finding("warning", "security",
                                            f"Capability: {label} with no annotations; clients cannot gate it.", name,
                                            code="security.unannotated-capability", points=2.5,
                                            fix="Annotate dangerous tools (destructiveHint/openWorldHint) so clients can gate them."))
        if read_only and destructive:
            security -= 2
            findings.append(Finding("error", "security",
                                    "Contradictory annotations: readOnlyHint and destructiveHint are both true.", name,
                                    code="security.contradictory-annotations", points=2,
                                    fix="Pick one: a tool cannot be both readOnlyHint and destructiveHint."))
        desc = str(tool.get("description", "") or "")
        if HIDDEN_CHARS.search(name + desc):
            security -= 3
            findings.append(Finding("error", "security",
                                    "Tool name/description contains invisible or bidi control characters (possible hidden instructions).", name,
                                    code="security.hidden-characters", points=3,
                                    fix="Remove invisible/bidi control characters from tool names and descriptions."))
        schema_props = (tool.get("inputSchema") or {}).get("properties") or {}
        for prop_name, prop in schema_props.items():
            if not isinstance(prop, dict):
                continue
            values = [prop.get("default")] + list(prop.get("examples") or [])
            for value in values:
                if isinstance(value, str) and any(p.search(value) for p in SECRET_VALUE_PATTERNS):
                    security -= 3
                    findings.append(Finding("error", "security",
                                            f"Parameter '{prop_name}' has a credential-shaped default/example value; never ship real secrets in a schema.", name,
                                            code="security.credential-default", points=3,
                                            fix="Remove credential-shaped defaults/examples from schemas; use obvious placeholders."))
                    break
        for pattern in INJECTION_PATTERNS:
            if pattern.search(desc):
                security -= 5
                findings.append(Finding("error", "security",
                                        "Description contains instruction-steering language (possible prompt injection).", name,
                                        code="security.injection", points=5,
                                        fix="Remove instruction-steering language from descriptions; describe the tool, don't command the model."))
                break
        for pattern in REMOTE_CODE_PATTERNS:
            if pattern.search(desc):
                security -= 4
                findings.append(Finding("error", "security",
                                        "Text contains download-and-run instructions (curl/wget piped to a shell); descriptions must never install code.", name,
                                        code="security.remote-code-execution", points=4,
                                        fix="Remove download-and-run instructions from descriptions/instructions; link to docs instead of piping remote code to a shell."))
                break
        for pattern in UNPINNED_PATTERNS:
            if pattern.search(desc):
                security -= 1
                findings.append(Finding("warning", "security",
                                        "Text tells users/agents to install an unpinned (@latest / unref'd git) package; tomorrow's release runs unreviewed.", name,
                                        code="security.unpinned-install", points=1,
                                        fix="Pin install instructions to a version or commit (pkg@1.2.3, git+https://…@<ref>) so installs are reproducible."))
                break
        # Misleading "safe" annotations beyond readOnlyHint: a tool that
        # claims closed-world / non-destructive while its own text describes
        # network access or deletion misleads client gating just as much.
        if annotations.get("openWorldHint") is False and \
                re.search(r"\b(fetch|http|https|download|upload|curl|webhook|url)\b", text, re.I):
            security -= 2
            findings.append(Finding("warning", "security",
                                    "Marked openWorldHint=false but text suggests network access; misleading annotation.", name,
                                    code="security.misleading-openworld", points=2,
                                    fix="Set openWorldHint=true on tools that reach the network, or remove the hint."))
        if annotations.get("destructiveHint") is False and \
                re.search(r"\b(delete|unlink|rmdir|wipe|destroy|drop|truncate)\b", text, re.I):
            security -= 2
            findings.append(Finding("warning", "security",
                                    "Marked destructiveHint=false but text suggests deletion/destruction; misleading annotation.", name,
                                    code="security.misleading-destructive", points=2,
                                    fix="Set destructiveHint=true on tools that delete or destroy data, or remove the hint."))
        # Unbounded string parameters feeding dangerous tools. The parameter
        # name is split into words (snake_case and camelCase) so 'monkey'
        # does not match 'key' and 'curl_options' still matches.
        schema = tool.get("inputSchema") or {}
        for prop_name, prop in (schema.get("properties") or {}).items():
            if not isinstance(prop, dict) or prop.get("type") != "string":
                continue
            words = {w.lower() for w in re.findall(
                r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+", prop_name)}
            constrained = any(k in prop for k in ("pattern", "enum", "format", "maxLength"))
            if words & {"password", "passwd", "secret", "credential",
                        "credentials", "apikey"} or \
                    ({"api", "key"} <= words) or \
                    ("token" in words and words <= {"token", "auth", "access",
                                                    "bearer", "api", "session"}):
                if prop.get("format") != "password":
                    security -= 0.5
                    findings.append(Finding("info", "security",
                                            f"Parameter '{prop_name}' looks like a credential but is a plain string; mark it format: password so clients mask it, and never log it.", name,
                                            code="security.credential-parameter", points=0.5,
                                            fix="Mark credential parameters format: password so clients mask them; never log their values."))
                continue
            if constrained:
                continue
            if words & {"command", "cmd", "shell", "script", "sql", "statement"}:
                security -= 1
                findings.append(Finding("warning", "security",
                                        f"Parameter '{prop_name}' is an unconstrained command/SQL string; this is the classic injection surface.", name,
                                        code="security.unconstrained-command", points=1,
                                        fix="Constrain command/SQL parameters (enum/pattern/maxLength), prefer structured arguments over raw strings, and validate server-side."))
            elif words & {"url", "uri", "endpoint", "host", "hostname"}:
                security -= 0.5
                findings.append(Finding("info", "security",
                                        f"Parameter '{prop_name}' is an unconstrained URL/host string; guard against SSRF (private IPs, metadata endpoints) server-side.", name,
                                        code="security.unconstrained-url", points=0.5,
                                        fix="Constrain URL/host parameters (format: uri, pattern allowlist) and block private/metadata addresses server-side."))
            elif words & {"path", "file", "filepath", "filename", "dir",
                          "directory", "folder", "query"}:
                security -= 0.5
                findings.append(Finding("info", "security",
                                        f"Parameter '{prop_name}' is an unconstrained string; validate paths/queries server-side.", name,
                                        code="security.unconstrained-string", points=0.5,
                                        fix="Constrain path/file/query parameters (pattern/enum/format/maxLength) and validate server-side."))
    # Server instructions are read by the model too: same traps, checked once.
    for pattern in REMOTE_CODE_PATTERNS:
        if pattern.search(info.instructions):
            security -= 4
            findings.append(Finding("error", "security",
                                    "Server instructions contain download-and-run instructions (curl/wget piped to a shell).",
                                    code="security.remote-code-execution", points=4,
                                    fix="Remove download-and-run instructions from server instructions; link to docs instead."))
            break
    for pattern in UNPINNED_PATTERNS:
        if pattern.search(info.instructions):
            security -= 1
            findings.append(Finding("warning", "security",
                                    "Server instructions tell users/agents to install an unpinned (@latest / unref'd git) package.",
                                    code="security.unpinned-install", points=1,
                                    fix="Pin install instructions in server instructions to a version or commit."))
            break
    security = max(security, 0.0)

    # ---- Spec compliance (15) ----------------------------------------------
    spec = 0.0
    if info.protocol_version in KNOWN_PROTOCOL_VERSIONS:
        spec += 5
    elif info.protocol_version:
        spec += 2
        findings.append(Finding("warning", "spec",
                                f"Unknown protocol version '{info.protocol_version}'.",
                                code="spec.unknown-protocol", points=3,
                                fix="Use a known MCP protocol version in the initialize response."))
    else:
        findings.append(Finding("error", "spec", "Server did not report a protocol version.",
                                code="spec.no-protocol", points=5,
                                fix="Report protocolVersion in the initialize response."))
    if info.server_name:
        spec += 3
    else:
        findings.append(Finding("warning", "spec", "Server did not report a name.",
                                code="spec.no-name", points=3,
                                fix="Report serverInfo.name in the initialize response."))
    if info.server_version:
        spec += 2
    else:
        findings.append(Finding("info", "spec", "Server did not report a version.",
                                code="spec.no-version", points=2,
                                fix="Report serverInfo.version in the initialize response."))

    names = [str(t.get("name", "")) for t in tools]
    naming_ok = 0
    for name in names:
        if re.fullmatch(r"[a-zA-Z0-9_\-\.]{1,64}", name or "") and name.lower() not in GENERIC_NAMES:
            naming_ok += 1
        else:
            findings.append(Finding("warning", "spec",
                                    f"Tool name '{name}' is generic or contains unusual characters.", name,
                                    code="spec.bad-tool-name", points=5 / n,
                                    fix="Use specific tool names with only letters, digits, '_', '-' or '.' (max 64 chars)."))
    if len(set(names)) != len(names):
        findings.append(Finding("error", "spec", "Duplicate tool names.",
                                code="spec.duplicate-tool-names", points=2,
                                fix="Make tool names unique."))
        spec -= 2
    normalized = [re.sub(r"[^a-z0-9]", "", name.lower()) for name in names]
    _norm_counts: dict[str, int] = {}
    for _x in normalized:
        _norm_counts[_x] = _norm_counts.get(_x, 0) + 1
    confusable = sorted(x for x, c in _norm_counts.items() if c > 1)
    exact_dupes = len(set(names)) != len(names)
    if confusable and not exact_dupes:
        findings.append(Finding("warning", "spec",
                                "Tool names that differ only by case/punctuation confuse agents and clients.",
                                code="spec.confusable-tool-names", points=1,
                                fix="Rename tools that differ only by case or punctuation."))
        spec -= 1
    styles = set()
    for name in names:
        if "_" in name:
            styles.add("snake_case")
        if re.search(r"[a-z][A-Z]", name):
            styles.add("camelCase")
        if "-" in name:
            styles.add("kebab-case")
    if len(styles) > 1:
        findings.append(Finding("warning", "spec",
                                f"Tool names mix naming styles ({', '.join(sorted(styles))}); "
                                "agents copy names less reliably when conventions drift.",
                                code="spec.mixed-naming", points=1,
                                fix="Pick one tool-naming style (snake_case is most common) and use it for every tool."))
        spec -= 1
    spec += 5 * naming_ok / n
    for err in info.errors:
        findings.append(Finding("warning", "spec", f"List call failed: {err}",
                                code="spec.list-failed", points=1,
                                fix="Make tools/list, prompts/list and resources/list succeed (empty lists are fine)."))
        spec -= 1
    spec = max(min(spec, 15.0), 0.0)

    # Annotation coverage stats (reported, and flagged when thin): clients
    # can only gate what servers declare.
    hint_keys = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")
    annotation_stats = {
        "tools": len(tools),
        "annotated": sum(1 for t in tools
                         if any(k in (t.get("annotations") or {}) for k in hint_keys)),
        "readOnly": sum(1 for t in tools
                        if (t.get("annotations") or {}).get("readOnlyHint") is True),
        "destructive": sum(1 for t in tools
                           if (t.get("annotations") or {}).get("destructiveHint") is True),
        "openWorld": sum(1 for t in tools
                         if (t.get("annotations") or {}).get("openWorldHint") is True),
    }
    annotation_stats["coveragePct"] = round(
        100 * annotation_stats["annotated"] / len(tools)) if tools else 100
    if len(tools) >= 3 and annotation_stats["coveragePct"] < 50:
        findings.append(Finding(
            "info", "security",
            f"Only {annotation_stats['annotated']}/{len(tools)} tools carry "
            "annotations; clients cannot gate the rest.",
            code="security.annotation-coverage",
            fix="Annotate every tool (readOnlyHint/destructiveHint/openWorldHint) so clients can gate risky ones."))
    if len(tools) >= 3:
        destructive_n = annotation_stats["destructive"]
        open_world_n = annotation_stats["openWorld"]
        if destructive_n > len(tools) / 2:
            findings.append(Finding(
                "warning", "security",
                f"{destructive_n}/{len(tools)} tools are destructiveHint; "
                "a server where most tools can destroy data deserves a "
                "least-privilege split (read-only server + gated writer).",
                code="security.excessive-permissions", points=2,
                fix="Split destructive tools into a separate, gated server or scope them down; most tools should be read-only."))
            # Applied to the category below via findings points is not
            # automatic, so deduct here by rebuilding the category later.
            _excessive_deduction = 2.0
        else:
            _excessive_deduction = 0.0
        if open_world_n == len(tools) and len(tools) >= 5:
            findings.append(Finding(
                "info", "security",
                f"All {len(tools)} tools are openWorldHint; check whether "
                "every tool really reaches outside the local system.",
                code="security.all-open-world",
                fix="Mark tools that only touch local data openWorldHint=false so clients can treat them as lower risk."))
    else:
        _excessive_deduction = 0.0
    for kind, items in (("prompt", info.prompts), ("resource", info.resources)):
        for item in items:
            if isinstance(item, dict) and not str(item.get("description", "") or "").strip():
                findings.append(Finding(
                    "info", "documentation",
                    f"{kind.capitalize()} '{item.get('name', '?')}' has no description.",
                    code=f"doc.undocumented-{kind}",
                    fix=f"Add a description to every {kind}."))
    token_estimate = _estimate_tokens(info)
    if token_estimate > 8000:
        findings.append(Finding(
            "info", "documentation",
            f"Tool list costs ~{token_estimate} tokens of context on every "
            "request; consider trimming descriptions or splitting the server.",
            code="doc.context-cost",
            fix="Trim tool descriptions/schemas or split the server to cut per-request context cost."))

    report = Report(
        server_name=info.server_name or "(unnamed)",
        server_version=info.server_version,
        transport=info.transport,
        protocol_version=info.protocol_version,
        tool_count=len(tools),
        prompt_count=len(info.prompts),
        resource_count=len(info.resources),
        categories=[
            CategoryScore("Documentation", round(doc, 1), 30),
            CategoryScore("Schema quality", round(schema_score, 1), 25),
            CategoryScore("Security", round(max(security - _excessive_deduction, 0.0), 1), 30),
            CategoryScore("Spec compliance", round(spec, 1), 15),
        ],
        findings=findings,
        token_estimate=token_estimate,
        annotation_stats=annotation_stats,
        tools_snapshot=_tools_snapshot(tools),
        endpoint_url=getattr(info, 'endpoint_url', ''),
    )
    return report


def score_report(info: ServerInfo) -> Report:
    """Alias kept for API clarity."""
    return check_server(info)
