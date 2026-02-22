"""
shared_logging.logger
─────────────────────
Dual-mode logger:
  • LOG_FORMAT=json   → structured JSON lines  (Docker / production)
  • LOG_FORMAT=color  → colorized human output (local dev, default)

Both modes write to stdout and read LOG_LEVEL from the environment.
"""

import json
import logging
import os
import sys
import traceback
from datetime import UTC, datetime

# ── ANSI palette ──────────────────────────────────────────────────────────────
_RESET = "\033[0m"
_BOLD = "\033[1m"
_COLORS = {
    "DEBUG": "\033[36m",  # Cyan
    "INFO": "\033[32m",  # Green
    "WARNING": "\033[33m",  # Yellow
    "ERROR": "\033[31m",  # Red
    "CRITICAL": "\033[41m",  # Red background
}


class _ColorFormatter(logging.Formatter):
    _FMT = (
        "{color}[{levelname:<8}]{reset} "
        "{bold}{asctime}{reset} | "
        "{filename}:{lineno} | {message}"
    )

    def format(self, record: logging.LogRecord) -> str:
        color = _COLORS.get(record.levelname, _RESET)
        fmt = self._FMT.format(
            color=color,
            bold=_BOLD,
            reset=_RESET,
            levelname="{levelname}",
            asctime="{asctime}",
            filename="{filename}",
            lineno="{lineno}",
            message="{message}",
        )
        formatter = logging.Formatter(fmt=fmt, datefmt="%Y-%m-%d %H:%M:%S", style="{")
        return formatter.format(record)


class _JsonFormatter(logging.Formatter):
    """
    Emits one JSON object per line — easy to ingest with Loki, Datadog,
    CloudWatch, or any log aggregator.
    """

    # Which standard LogRecord fields to skip (we rename / restructure them)
    _SKIP = frozenset(
        {
            "args",
            "created",
            "exc_info",
            "exc_text",
            "filename",
            "funcName",
            "levelname",
            "levelno",
            "lineno",
            "message",
            "module",
            "msecs",
            "msg",
            "name",
            "pathname",
            "process",
            "processName",
            "relativeCreated",
            "stack_info",
            "thread",
            "threadName",
        }
    )

    def format(self, record: logging.LogRecord) -> str:
        record.getMessage()  # merges args into msg

        payload: dict = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "file": record.filename,
            "line": record.lineno,
            "function": record.funcName,
            "service": os.getenv("SERVICE_NAME", "unknown"),
        }

        # Attach exception info when present
        if record.exc_info:
            payload["exception"] = {
                "type": record.exc_info[0].__name__ if record.exc_info[0] else None,
                "message": str(record.exc_info[1]),
                "stacktrace": traceback.format_exception(*record.exc_info),
            }

        # Pass through any extra fields the caller added via `extra={}`
        for key, val in record.__dict__.items():
            if key not in self._SKIP and not key.startswith("_"):
                payload[key] = val

        return json.dumps(payload, default=str)


# ── Bootstrap ─────────────────────────────────────────────────────────────────


def _parse_level(raw: str) -> int:
    level = logging.getLevelName(raw.strip().upper())
    if not isinstance(level, int):
        raise ValueError(
            f"Invalid LOG_LEVEL '{raw}'. "
            "Choose from: DEBUG, INFO, WARNING, ERROR, CRITICAL"
        )
    return level


def _build_handler() -> logging.StreamHandler:
    handler = logging.StreamHandler(sys.stdout)
    fmt = os.getenv("LOG_FORMAT", "color").lower()
    handler.setFormatter(_JsonFormatter() if fmt == "json" else _ColorFormatter())
    return handler


def _root() -> logging.Logger:
    """Return (and lazily initialise) the shared 'app' root logger."""
    root = logging.getLogger("app")
    if not root.handlers:
        root.setLevel(_parse_level(os.getenv("LOG_LEVEL", "INFO")))
        root.addHandler(_build_handler())
        root.propagate = False
    return root


def get_logger(name: str) -> logging.Logger:
    """
    Return a child logger under the 'app' hierarchy.

    Usage
    -----
    from shared_logging import get_logger

    log = get_logger(__name__)
    log.info("Server started", extra={"port": 8080})   # extra fields → JSON
    """
    _root()  # ensure root is initialised
    return logging.getLogger(f"app.{name}" if not name.startswith("app") else name)
