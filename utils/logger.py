"""
utils/logger.py — Structured logger.

Features:
  - Console handler with colour (INFO+)
  - Rotating file handler in logs/ (DEBUG+)
  - One call: get_logger(__name__)
"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

_INITIALISED = False
_LOG_DIR = Path("logs")
_LOG_LEVEL = "INFO"

# ANSI colours for console
_COLOURS = {
    "DEBUG": "\033[36m",    # cyan
    "INFO": "\033[32m",     # green
    "WARNING": "\033[33m",  # yellow
    "ERROR": "\033[31m",    # red
    "CRITICAL": "\033[35m", # magenta
    "RESET": "\033[0m",
}


class _ColourFormatter(logging.Formatter):
    FMT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    DATEFMT = "%Y-%m-%d %H:%M:%S"

    def format(self, record: logging.LogRecord) -> str:
        colour = _COLOURS.get(record.levelname, _COLOURS["RESET"])
        reset = _COLOURS["RESET"]
        formatter = logging.Formatter(
            f"{colour}{self.FMT}{reset}", datefmt=self.DATEFMT
        )
        return formatter.format(record)


def configure_logging(log_level: str = "INFO", log_dir: Path = Path("logs")) -> None:
    """Call once at startup (app.py __main__ block)."""
    global _INITIALISED, _LOG_DIR, _LOG_LEVEL
    if _INITIALISED:
        return

    _LOG_DIR = log_dir
    _LOG_LEVEL = log_level
    _LOG_DIR.mkdir(parents=True, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)  # handlers filter independently

    # Console — INFO+
    ch = logging.StreamHandler(sys.stdout)
    ch.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    ch.setFormatter(_ColourFormatter())
    root.addHandler(ch)

    # Rotating file — DEBUG+  (5 MB × 3 backups)
    fh = RotatingFileHandler(
        _LOG_DIR / "mcp_client.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    root.addHandler(fh)

    # Silence noisy third-party libs
    for noisy in ("httpx", "httpcore", "openai", "langchain", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    _INITIALISED = True


def get_logger(name: str) -> logging.Logger:
    """Return a module-level logger. configure_logging() must be called first."""
    if not _INITIALISED:
        configure_logging()  # safe default for tests / imports before startup
    return logging.getLogger(name)
