"""JSON Schema for the ``check --json`` report (schemaVersion 1).

Print it with ``mcp-score schema`` or read ``docs/report.schema.json``.
Consumers can validate reports in CI and pin to ``schemaVersion``.
"""

from __future__ import annotations

REPORT_SCHEMA_VERSION = "1"

REPORT_SCHEMA: dict = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://github.com/banderBR/mcp-score/blob/main/docs/report.schema.json",
    "title": "MCP Score report",
    "description": "Output of `mcp-score check --json` (schemaVersion 1).",
    "type": "object",
    "required": ["schemaVersion", "server", "counts", "score", "grade",
                 "tokenEstimate", "categories", "findings", "suggestions"],
    "properties": {
        "schemaVersion": {"type": "string", "const": REPORT_SCHEMA_VERSION},
        "server": {
            "type": "object",
            "required": ["name", "version", "transport", "protocolVersion"],
            "properties": {
                "name": {"type": "string"},
                "version": {"type": "string"},
                "transport": {"type": "string"},
                "protocolVersion": {"type": "string"},
            },
        },
        "counts": {
            "type": "object",
            "required": ["tools", "prompts", "resources"],
            "properties": {
                "tools": {"type": "integer", "minimum": 0},
                "prompts": {"type": "integer", "minimum": 0},
                "resources": {"type": "integer", "minimum": 0},
            },
        },
        "score": {"type": "integer", "minimum": 0, "maximum": 100},
        "grade": {"type": "string", "enum": ["A", "B", "C", "D", "F"]},
        "tokenEstimate": {"type": "integer", "minimum": 0},
        "annotations": {
            "type": "object",
            "properties": {
                "tools": {"type": "integer", "minimum": 0},
                "annotated": {"type": "integer", "minimum": 0},
                "readOnly": {"type": "integer", "minimum": 0},
                "destructive": {"type": "integer", "minimum": 0},
                "openWorld": {"type": "integer", "minimum": 0},
                "coveragePct": {"type": "number", "minimum": 0, "maximum": 100},
            },
        },
        "categories": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["name", "earned", "possible"],
                "properties": {
                    "name": {"type": "string"},
                    "earned": {"type": "number", "minimum": 0},
                    "possible": {"type": "number", "exclusiveMinimum": 0},
                },
            },
        },
        "findings": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["severity", "category", "tool", "message",
                             "code", "points", "fix"],
                "properties": {
                    "severity": {"type": "string",
                                 "enum": ["error", "warning", "info"]},
                    "category": {"type": "string"},
                    "tool": {"type": "string"},
                    "message": {"type": "string"},
                    "code": {"type": "string"},
                    "points": {"type": "number", "minimum": 0},
                    "fix": {"type": "string"},
                },
            },
        },
        "suggestions": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["fix", "points", "count", "tools", "codes"],
                "properties": {
                    "fix": {"type": "string"},
                    "points": {"type": "number", "minimum": 0},
                    "count": {"type": "integer", "minimum": 0},
                    "tools": {"type": "array", "items": {"type": "string"}},
                    "codes": {"type": "array", "items": {"type": "string"}},
                },
            },
        },
        "history": {
            "type": "object",
            "properties": {
                "previousScore": {"type": ["integer", "null"]},
                "delta": {"type": ["integer", "null"]},
                "runs": {"type": "integer", "minimum": 0},
            },
        },
    },
}
