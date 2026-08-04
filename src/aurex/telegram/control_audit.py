"""Append-only audit journal for supervised conversational controls."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from typing import Any


class ControlAuditRepository:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        chat_id: str,
        phase: str,
        action: str,
        *,
        source: str,
        request: str | None = None,
        detail: Any = None,
    ) -> None:
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "chat_id": str(chat_id),
            "phase": phase,
            "action": action,
            "source": source,
            "request": (request or "")[:500],
            "detail": self._safe(detail),
        }
        with self._lock, self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(payload, sort_keys=True, default=str) + "\n")

    @classmethod
    def _safe(cls, value: Any) -> Any:
        if isinstance(value, dict):
            return {
                str(key): "[REDACTED]" if any(
                    marker in str(key).lower()
                    for marker in ("password", "token", "secret", "credential")
                ) else cls._safe(item)
                for key, item in value.items()
            }
        if isinstance(value, (list, tuple)):
            return [cls._safe(item) for item in value]
        return value
