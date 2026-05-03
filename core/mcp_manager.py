"""
core/mcp_manager.py — Production MCP client manager.

Responsibilities:
  - Lazy async initialisation (once per Streamlit session)
  - Multi-server connection with per-server health tracking
  - Tool registry with O(1) lookup
  - Retry logic with exponential back-off
  - Graceful degradation: if one server fails, others still work
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_core.tools import BaseTool

from config.servers import build_server_registry
from config.settings import settings
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class ServerHealth:
    name: str
    connected: bool = False
    tool_count: int = 0
    last_error: str = ""
    connected_at: float = 0.0


@dataclass
class MCPSession:
    """Everything the Streamlit session needs, initialised once."""
    client: MultiServerMCPClient
    tools: list[BaseTool]
    tool_by_name: dict[str, BaseTool]
    server_health: dict[str, ServerHealth]
    initialised_at: float = field(default_factory=time.time)

    @property
    def tool_names(self) -> list[str]:
        return list(self.tool_by_name.keys())

    @property
    def healthy_servers(self) -> list[str]:
        return [s for s, h in self.server_health.items() if h.connected]


async def _try_connect_server(
    name: str, config: dict[str, Any]
) -> tuple[str, bool, str]:
    """
    Attempt a single-server connection to verify it's reachable.
    Returns (name, success, error_message).
    This is best-effort: if a server is unreachable we log and continue.
    """
    try:
        test_client = MultiServerMCPClient({name: config})
        tools = await asyncio.wait_for(
            test_client.get_tools(), timeout=settings.tool_timeout_seconds
        )
        logger.info("Server '%s' OK — %d tools discovered", name, len(tools))
        return name, True, ""
    except asyncio.TimeoutError:
        msg = f"Timeout after {settings.tool_timeout_seconds}s"
        logger.warning("Server '%s' TIMEOUT: %s", name, msg)
        return name, False, msg
    except Exception as exc:
        msg = str(exc)
        logger.warning("Server '%s' FAILED: %s", name, msg)
        return name, False, msg


async def build_mcp_session() -> MCPSession:
    """
    Build a fully-initialised MCPSession.
    - Probes each server independently
    - Includes only reachable servers in the final client
    - Falls back to an empty tool set if ALL servers fail
    """
    registry = build_server_registry()
    if not registry:
        logger.error("No MCP servers configured — returning empty session")
        return _empty_session()

    logger.info("Probing %d MCP server(s)…", len(registry))

    # Probe all servers concurrently
    probes = await asyncio.gather(
        *[_try_connect_server(name, cfg) for name, cfg in registry.items()],
        return_exceptions=False,
    )

    health_map: dict[str, ServerHealth] = {}
    live_registry: dict[str, Any] = {}

    for name, ok, err in probes:
        h = ServerHealth(name=name)
        if ok:
            h.connected = True
            h.connected_at = time.time()
            live_registry[name] = registry[name]
        else:
            h.last_error = err
        health_map[name] = h

    if not live_registry:
        logger.error("All MCP servers unreachable — returning empty session")
        return _empty_session(health_map)

    # Build final client with live servers only
    logger.info("Connecting to %d live server(s): %s", len(live_registry), list(live_registry))
    client = MultiServerMCPClient(live_registry)
    tools: list[BaseTool] = await asyncio.wait_for(
        client.get_tools(), timeout=settings.tool_timeout_seconds
    )

    # Annotate health with tool counts per server
    tool_by_name: dict[str, BaseTool] = {}
    for tool in tools:
        tool_by_name[tool.name] = tool
        # Tag which server owns this tool (best-effort)
        for sname in live_registry:
            if tool.name.startswith(sname) or hasattr(tool, "_server_name") and tool._server_name == sname:  # type: ignore[attr-defined]
                health_map[sname].tool_count += 1
                break

    logger.info(
        "MCPSession ready — %d tools across %d servers", len(tools), len(live_registry)
    )
    return MCPSession(
        client=client,
        tools=tools,
        tool_by_name=tool_by_name,
        server_health=health_map,
    )


def _empty_session(health_map: dict[str, ServerHealth] | None = None) -> MCPSession:
    from langchain_mcp_adapters.client import MultiServerMCPClient as _C
    return MCPSession(
        client=_C({}),
        tools=[],
        tool_by_name={},
        server_health=health_map or {},
    )


async def invoke_tool_with_retry(
    session: MCPSession,
    tool_name: str,
    args: dict[str, Any],
) -> Any:
    """
    Invoke a tool with retry + exponential back-off.
    Raises RuntimeError after max_retries exhausted.
    """
    tool = session.tool_by_name.get(tool_name)
    if tool is None:
        raise ValueError(f"Tool '{tool_name}' not found in registry. Available: {session.tool_names}")

    last_exc: Exception | None = None
    for attempt in range(1, settings.max_retries + 2):  # +2 = initial + retries
        try:
            logger.debug("Invoking tool '%s' (attempt %d) args=%s", tool_name, attempt, args)
            result = await asyncio.wait_for(
                tool.ainvoke(args), timeout=settings.tool_timeout_seconds
            )
            logger.debug("Tool '%s' succeeded on attempt %d", tool_name, attempt)
            return result
        except asyncio.TimeoutError as exc:
            last_exc = exc
            logger.warning("Tool '%s' timed out (attempt %d/%d)", tool_name, attempt, settings.max_retries + 1)
        except Exception as exc:
            last_exc = exc
            logger.warning("Tool '%s' error (attempt %d): %s", tool_name, attempt, exc)

        if attempt <= settings.max_retries:
            wait = 2 ** (attempt - 1)  # 1s, 2s, 4s…
            logger.info("Retrying tool '%s' in %ds…", tool_name, wait)
            await asyncio.sleep(wait)

    raise RuntimeError(
        f"Tool '{tool_name}' failed after {settings.max_retries + 1} attempts. "
        f"Last error: {last_exc}"
    )
