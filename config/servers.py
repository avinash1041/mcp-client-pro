"""
config/servers.py — MCP server registry.

Add / remove servers here only. The client core picks this up automatically.
Each entry follows the MultiServerMCPClient dict schema.
"""

from __future__ import annotations

import shutil
import sys
from typing import Any

from config.settings import settings
from utils.logger import get_logger

logger = get_logger(__name__)


def _uv_path() -> str:
    """Locate 'uv' on PATH or fall back to sys.executable."""
    uv = shutil.which("uv")
    if uv:
        return uv
    logger.warning("'uv' not found on PATH; falling back to python for math server")
    return sys.executable


def build_server_registry() -> dict[str, dict[str, Any]]:
    """
    Return only the servers that are fully configured.
    Remote servers are included only when their URL is set.
    Stdio servers are included only when their script path is set.
    """
    registry: dict[str, dict[str, Any]] = {}

    # ── Remote: Expense tracker (streamable HTTP / SSE) ───────────────────
    if settings.expense_server_url:
        registry["expense"] = {
            "transport": "streamable_http",
            "url": settings.expense_server_url,
        }
        logger.info("Registered remote MCP server: expense @ %s", settings.expense_server_url)

    # ── Remote: Weather (optional) ────────────────────────────────────────
    if settings.weather_server_url:
        registry["weather"] = {
            "transport": "streamable_http",
            "url": settings.weather_server_url,
        }
        logger.info("Registered remote MCP server: weather @ %s", settings.weather_server_url)

    # ── Remote: Custom (optional) ─────────────────────────────────────────
    if settings.custom_server_url:
        registry["custom"] = {
            "transport": "streamable_http",
            "url": settings.custom_server_url,
        }
        logger.info("Registered remote MCP server: custom @ %s", settings.custom_server_url)

    # ── Local stdio: Math server ──────────────────────────────────────────
    if settings.math_server_script:
        registry["math"] = {
            "transport": "stdio",
            "command": _uv_path(),
            "args": ["run", "fastmcp", "run", settings.math_server_script],
        }
        logger.info("Registered local MCP server: math (stdio)")

    if not registry:
        logger.warning(
            "No MCP servers configured. Set EXPENSE_SERVER_URL or MATH_SERVER_SCRIPT in .env"
        )

    return registry
