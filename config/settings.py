"""
config/settings.py — Centralised ENV-driven settings via Pydantic v2.
All secrets come from .env; nothing hardcoded.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # ── LLM ──────────────────────────────────────────────────────────────
    openai_api_key: str = Field(..., alias="OPENAI_API_KEY")
    llm_model: str = Field("gpt-4o", alias="LLM_MODEL")
    llm_temperature: float = Field(0.0, alias="LLM_TEMPERATURE")
    llm_max_tokens: int = Field(4096, alias="LLM_MAX_TOKENS")

    # ── App ───────────────────────────────────────────────────────────────
    app_title: str = Field("MCP Multi-Server Chat", alias="APP_TITLE")
    app_icon: str = Field("🧰", alias="APP_ICON")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        "INFO", alias="LOG_LEVEL"
    )
    log_dir: Path = Field(Path("logs"), alias="LOG_DIR")

    # ── MCP server URLs (remote / SSE) ────────────────────────────────────
    expense_server_url: str = Field(
        "https://splendid-gold-dingo.fastmcp.app/mcp",
        alias="EXPENSE_SERVER_URL",
    )
    weather_server_url: str | None = Field(None, alias="WEATHER_SERVER_URL")
    custom_server_url: str | None = Field(None, alias="CUSTOM_SERVER_URL")

    # ── MCP server local commands (stdio) ─────────────────────────────────
    math_server_command: str = Field("uv", alias="MATH_SERVER_COMMAND")
    math_server_script: str = Field("", alias="MATH_SERVER_SCRIPT")

    # ── Retry / resilience ────────────────────────────────────────────────
    tool_timeout_seconds: int = Field(30, alias="TOOL_TIMEOUT_SECONDS")
    max_retries: int = Field(2, alias="MAX_RETRIES")

    @field_validator("log_dir", mode="before")
    @classmethod
    def ensure_log_dir(cls, v: str | Path) -> Path:
        p = Path(v)
        p.mkdir(parents=True, exist_ok=True)
        return p


# Singleton — import this everywhere
settings = AppSettings()
