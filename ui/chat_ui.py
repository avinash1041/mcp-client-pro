"""
ui/chat_ui.py — Streamlit chat interface.

Features:
  - Async session initialisation with spinner
  - Server health sidebar with live status badges
  - Tool-call trace (expandable, not cluttering chat)
  - Copy-to-clipboard for assistant messages
  - Clear conversation button
  - Latency display per response
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

import streamlit as st
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from config.settings import settings
from core.agent import SYSTEM_PROMPT, build_llm, run_agent
from core.mcp_manager import MCPSession, ServerHealth, build_mcp_session
from utils.logger import get_logger

logger = get_logger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Session bootstrap
# ─────────────────────────────────────────────────────────────────────────────

def _init_session() -> None:
    """Initialise MCP session + LLM once per Streamlit session."""
    if st.session_state.get("mcp_initialised"):
        return

    with st.spinner("Connecting to MCP servers…"):
        session: MCPSession = asyncio.run(build_mcp_session())

    from core.agent import build_llm
    llm = build_llm(session)

    st.session_state.mcp_session = session
    st.session_state.llm = llm
    st.session_state.history = [SystemMessage(content=SYSTEM_PROMPT)]
    st.session_state.chat_meta: list[dict] = []  # per-turn metadata
    st.session_state.mcp_initialised = True

    n_tools = len(session.tools)
    n_servers = len(session.healthy_servers)
    logger.info("Session initialised: %d tools across %d servers", n_tools, n_servers)


# ─────────────────────────────────────────────────────────────────────────────
# Sidebar
# ─────────────────────────────────────────────────────────────────────────────

def _render_sidebar() -> None:
    session: MCPSession = st.session_state.mcp_session

    with st.sidebar:
        st.markdown(f"## {settings.app_icon} {settings.app_title}")
        st.divider()

        # ── Server health ────────────────────────────────────────────────
        st.markdown("### MCP Servers")
        if not session.server_health:
            st.warning("No servers configured.")
        else:
            for name, h in session.server_health.items():
                status_icon = "🟢" if h.connected else "🔴"
                label = f"{status_icon} **{name}**"
                if h.connected:
                    label += f" — {h.tool_count or '?'} tool(s)"
                    st.markdown(label)
                else:
                    st.markdown(label)
                    st.caption(f"Error: {h.last_error or 'unknown'}")

        st.divider()

        # ── Tools list ───────────────────────────────────────────────────
        with st.expander(f"🛠 Tools ({len(session.tools)})", expanded=False):
            if session.tools:
                for t in session.tools:
                    st.markdown(f"- `{t.name}`")
            else:
                st.caption("No tools available.")

        st.divider()

        # ── Controls ─────────────────────────────────────────────────────
        if st.button("🗑 Clear conversation", use_container_width=True):
            st.session_state.history = [SystemMessage(content=SYSTEM_PROMPT)]
            st.session_state.chat_meta = []
            st.rerun()

        st.divider()
        st.caption(f"Model: `{settings.llm_model}`")
        st.caption(f"Log level: `{settings.log_level}`")


# ─────────────────────────────────────────────────────────────────────────────
# Chat rendering
# ─────────────────────────────────────────────────────────────────────────────

def _render_history() -> None:
    """Render chat bubbles; skip SystemMessage and intermediate tool-call AIMessages."""
    history = st.session_state.history
    meta_list: list[dict] = st.session_state.get("chat_meta", [])
    user_turn_idx = 0

    for msg in history:
        if isinstance(msg, HumanMessage):
            with st.chat_message("user"):
                st.markdown(msg.content)
            user_turn_idx += 1

        elif isinstance(msg, AIMessage):
            # Skip intermediate messages that contain tool_calls
            if getattr(msg, "tool_calls", None):
                continue
            if not msg.content:
                continue

            with st.chat_message("assistant"):
                st.markdown(msg.content)

                # Attach metadata if available
                turn_meta: dict = {}
                if meta_list and user_turn_idx - 1 < len(meta_list):
                    turn_meta = meta_list[user_turn_idx - 1]

                if turn_meta:
                    cols = st.columns([3, 1])
                    with cols[0]:
                        tools_used = turn_meta.get("tool_calls_made", [])
                        if tools_used:
                            with st.expander(f"🔧 Tools used: {', '.join(tools_used)}", expanded=False):
                                st.json(tools_used)
                    with cols[1]:
                        ms = turn_meta.get("latency_ms", 0)
                        st.caption(f"⏱ {ms}ms")


# ─────────────────────────────────────────────────────────────────────────────
# Main entry point
# ─────────────────────────────────────────────────────────────────────────────

def run_app() -> None:
    st.set_page_config(
        page_title=settings.app_title,
        page_icon=settings.app_icon,
        layout="wide",
    )

    _init_session()
    _render_sidebar()

    st.title(f"{settings.app_icon} {settings.app_title}")

    _render_history()

    # ── Chat input ────────────────────────────────────────────────────────
    user_text = st.chat_input("Ask me anything…")
    if not user_text:
        return

    # Show user message immediately
    with st.chat_message("user"):
        st.markdown(user_text)

    from langchain_core.messages import HumanMessage as HM
    st.session_state.history.append(HM(content=user_text))
    logger.info("User: %s", user_text[:120])

    # Run agent
    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            final_text, updated_history, meta = asyncio.run(
                run_agent(
                    history=st.session_state.history,
                    session=st.session_state.mcp_session,
                    llm=st.session_state.llm,
                )
            )

        st.markdown(final_text)

        # Show tool trace inline
        tools_used = meta.get("tool_calls_made", [])
        if tools_used:
            with st.expander(f"🔧 Tools used: {', '.join(tools_used)}", expanded=False):
                st.json(tools_used)
        st.caption(f"⏱ {meta.get('latency_ms', 0)}ms · {meta.get('iterations', 1)} iteration(s)")

    # Persist updated history and metadata
    st.session_state.history = updated_history
    st.session_state.chat_meta.append(meta)
    logger.info(
        "Response delivered. tools=%s latency=%dms",
        tools_used, meta.get("latency_ms", 0),
    )
