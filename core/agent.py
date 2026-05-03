"""
core/agent.py — LLM agent with full agentic tool-call loop.

Features:
  - Multi-turn tool execution (agent loop, not just one pass)
  - Correct LangChain message ordering (AIMessage → ToolMessages → final)
  - Per-call latency tracking
  - Streaming-ready (returns final AIMessage)
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import AsyncIterator

from langchain_openai import ChatOpenAI
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)

from config.settings import settings
from core.mcp_manager import MCPSession, invoke_tool_with_retry
from utils.logger import get_logger

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are a helpful assistant with access to multiple tools.
When you need to use tools, use them precisely and efficiently.
After all tool calls are complete, provide a clear, concise final answer.
Do not narrate status updates or explain that you are calling tools — just do it.
"""

MAX_AGENT_ITERATIONS = 8  # guard against infinite loops


def build_llm(session: MCPSession) -> ChatOpenAI:
    """Create an LLM instance bound to all available tools."""
    llm = ChatOpenAI(
        model=settings.llm_model,
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
        api_key=settings.openai_api_key,
    )
    if session.tools:
        return llm.bind_tools(session.tools)  # type: ignore[return-value]
    return llm  # type: ignore[return-value]


async def run_agent(
    history: list[BaseMessage],
    session: MCPSession,
    llm: ChatOpenAI,
) -> tuple[str, list[BaseMessage], dict]:
    """
    Run the full agentic loop:
      1. LLM decides → tool_calls or final answer
      2. Execute tools concurrently
      3. Feed results back → repeat until no more tool calls (or max iterations)

    Returns:
      (final_text, updated_history, metadata)
    """
    start = time.perf_counter()
    meta: dict = {"tool_calls_made": [], "iterations": 0, "latency_ms": 0}
    current_history = list(history)

    if not any(isinstance(m, SystemMessage) for m in current_history):
        current_history.insert(0, SystemMessage(content=SYSTEM_PROMPT))

    for iteration in range(1, MAX_AGENT_ITERATIONS + 1):
        meta["iterations"] = iteration
        logger.debug("Agent iteration %d — history length: %d", iteration, len(current_history))

        response: AIMessage = await llm.ainvoke(current_history)  # type: ignore[assignment]
        tool_calls = getattr(response, "tool_calls", None) or []

        if not tool_calls:
            # No tool calls → this is the final answer
            final_text = response.content or ""
            current_history.append(response)
            meta["latency_ms"] = round((time.perf_counter() - start) * 1000)
            logger.info(
                "Agent done in %d iteration(s), %d tool call(s), %.0fms",
                iteration, len(meta["tool_calls_made"]), meta["latency_ms"],
            )
            return final_text, current_history, meta

        # ── Append assistant message WITH tool_calls (required ordering) ──
        current_history.append(response)
        logger.info("Iteration %d: executing %d tool(s)", iteration, len(tool_calls))

        # ── Execute tools concurrently ─────────────────────────────────────
        async def _exec(tc: dict) -> ToolMessage:
            name = tc["name"]
            raw_args = tc.get("args") or {}
            if isinstance(raw_args, str):
                try:
                    raw_args = json.loads(raw_args)
                except Exception:
                    raw_args = {}
            meta["tool_calls_made"].append(name)
            logger.info("  → tool: %s  args: %s", name, raw_args)
            try:
                result = await invoke_tool_with_retry(session, name, raw_args)
                content = json.dumps(result) if not isinstance(result, str) else result
                logger.debug("  ← tool: %s  result preview: %.120s", name, content)
            except Exception as exc:
                content = json.dumps({"error": str(exc)})
                logger.error("  ✗ tool: %s  error: %s", name, exc)
            return ToolMessage(tool_call_id=tc["id"], content=content)

        tool_messages = await asyncio.gather(*[_exec(tc) for tc in tool_calls])
        current_history.extend(tool_messages)

    # Max iterations hit — ask LLM to summarise with what it has
    logger.warning("Agent hit max iterations (%d) — forcing final answer", MAX_AGENT_ITERATIONS)
    current_history.append(
        HumanMessage(content="Please summarise what you have found so far.")
    )
    fallback: AIMessage = await llm.ainvoke(current_history)  # type: ignore[assignment]
    final_text = fallback.content or "I reached the maximum number of tool-call iterations."
    current_history.append(fallback)
    meta["latency_ms"] = round((time.perf_counter() - start) * 1000)
    return final_text, current_history, meta
