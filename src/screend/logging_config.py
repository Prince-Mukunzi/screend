"""Structured logging setup for screend."""

from __future__ import annotations

import logging
import logging.handlers
import re
import sys
from pathlib import Path

from rich.console import Console
from rich.logging import RichHandler

_initialized = False

# Strip Rich markup tags from file logs
_RICH_MARKUP_RE = re.compile(r"\[/?[a-z_ ]+\]", re.I)


class _StripMarkupFilter(logging.Filter):
    """Remove Rich markup from log records before file output."""

    def filter(self, record: logging.LogRecord) -> bool:
        if hasattr(record, "msg") and isinstance(record.msg, str):
            record.msg = _RICH_MARKUP_RE.sub("", record.msg)
        return True


def setup_logging(log_dir: Path, level: str = "INFO") -> logging.Logger:
    """Configure logging with both Rich console output and rotating file logs.

    Args:
        log_dir: Directory for log files.
        level: Log level string (DEBUG, INFO, WARNING, ERROR).

    Returns:
        The root 'screend' logger.
    """
    global _initialized
    if _initialized:
        return logging.getLogger("screend")

    # Ensure log directory exists
    log_dir.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger("screend")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.handlers.clear()

    # ── Rich console handler ──────────────────────────────────────────────
    console = Console(stderr=True)
    console_handler = RichHandler(
        console=console,
        show_time=True,
        show_path=False,
        markup=True,
        rich_tracebacks=True,
        tracebacks_show_locals=False,
    )
    console_handler.setLevel(logging.DEBUG)
    console_fmt = logging.Formatter("%(message)s", datefmt="[%X]")
    console_handler.setFormatter(console_fmt)
    logger.addHandler(console_handler)

    # ── Rotating file handler ─────────────────────────────────────────────
    file_handler = logging.handlers.RotatingFileHandler(
        log_dir / "screend.log",
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.addFilter(_StripMarkupFilter())
    file_fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(file_fmt)
    logger.addHandler(file_handler)

    # ── Prevent duplicate logs from propagation ───────────────────────────
    logger.propagate = False

    # ── Capture unhandled exceptions ──────────────────────────────────────
    def _exception_handler(exc_type, exc_value, exc_tb):  # type: ignore[no-untyped-def]
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_tb))

    sys.excepthook = _exception_handler

    _initialized = True
    logger.info("Logging initialized → %s", log_dir / "screend.log")
    return logger


def get_logger(name: str) -> logging.Logger:
    """Get a child logger under the screend namespace."""
    return logging.getLogger(f"screend.{name}")
