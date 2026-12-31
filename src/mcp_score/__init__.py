"""MCP Score — quality and security checker for Model Context Protocol servers."""

__version__ = "0.10.0"

from .badge import badge_endpoint, badge_svg  # noqa: E402,F401
from .checker import check_server, score_report  # noqa: E402,F401
from .client import MCPClientError, fetch_server_info  # noqa: E402,F401
from .compare import compare_reports, load_report  # noqa: E402,F401
from .config import apply_ignore, load_config  # noqa: E402,F401
from .gates import PRESETS, evaluate_gates, parse_fail_on, resolve_gates  # noqa: E402,F401
from .report_schema import REPORT_SCHEMA  # noqa: E402,F401
from .history import append_history, load_history  # noqa: E402,F401
from .outputs import render_junit, render_sarif  # noqa: E402,F401
from .plan import build_plan  # noqa: E402,F401
from .scaffold import init_repo  # noqa: E402,F401

__all__ = ["__version__", "check_server", "score_report", "fetch_server_info",
           "MCPClientError", "load_config", "apply_ignore", "compare_reports",
           "load_report", "append_history", "load_history", "badge_svg",
           "render_sarif", "render_junit", "init_repo", "build_plan",
           "badge_endpoint", "PRESETS", "evaluate_gates",
           "parse_fail_on", "resolve_gates", "REPORT_SCHEMA"]
