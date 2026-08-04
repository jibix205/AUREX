"""Structured, safe-to-call-once logging setup with rotating file output."""

import json
import logging
import sys
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any


class JsonFormatter(logging.Formatter):
    """Emit machine-readable logs while preserving correlation metadata."""

    def format(self, record: logging.LogRecord) -> str:
        """Serialize standard operational fields to one JSON log line."""
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": getattr(record, "correlation_id", "-"),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, sort_keys=True)


def configure_logging(level: int = logging.INFO, log_directory: Path | None = None) -> logging.Logger:
    """Configure console and bounded rotating JSON logs once, then return the logger."""
    logger = logging.getLogger("aurex")
    if logger.handlers:
        return logger
    logger.setLevel(level)
    logger.propagate = False
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(JsonFormatter())
    logger.addHandler(console)
    if log_directory is not None:
        log_directory.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_directory / "aurex.jsonl", maxBytes=5_000_000, backupCount=10, encoding="utf-8"
        )
        file_handler.setFormatter(JsonFormatter())
        logger.addHandler(file_handler)
    return logger
