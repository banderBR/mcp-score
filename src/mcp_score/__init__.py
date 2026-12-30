"""MCP Score — quality and security checker for Model Context Protocol servers."""

__version__ = "0.5.0"

from .checker import check_server, score_report  # noqa: E402,F401
from .client import MCPClientError, fetch_server_info  # noqa: E402,F401
from .config import apply_ignore, load_config  # noqa: E402,F401

__all__ = ["__version__", "check_server", "score_report", "fetch_server_info",
           "MCPClientError", "load_config", "apply_ignore"]
