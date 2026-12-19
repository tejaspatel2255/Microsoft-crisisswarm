"""Structured JSON-lines logging setup for CrisisSwarm."""
from __future__ import annotations

import contextvars
import json
import logging
import os
from datetime import datetime, timezone

run_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("run_id", default="")


class JsonLinesFormatter(logging.Formatter):
    """Format log records as single-line JSON objects with run_id."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "run_id": run_id_var.get(""),
        }
        return json.dumps(payload, default=str)


def configure_logging() -> None:
    """Configure the root logger once with JsonLinesFormatter."""
    root = logging.getLogger()
    if getattr(root, "_crisisswarm_configured", False):
        return
    level_name = os.environ.get("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    root.setLevel(level)
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLinesFormatter())
    root.handlers.clear()
    root.addHandler(handler)
    root._crisisswarm_configured = True  # type: ignore[attr-defined]


configure_logging()
