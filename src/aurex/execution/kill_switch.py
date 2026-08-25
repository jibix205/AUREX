"""Persistent global kill switch; survives process restart via KnowledgeBaseRepository."""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

CATEGORY = "global_kill_switch"
KEY = "state"
_logger = logging.getLogger("aurex.execution.kill_switch")


class GlobalKillSwitch:
    """Persistent, process-restart-safe kill switch.

    All broker-mutating operations in UniversalExecutionEngine check this switch
    before sending anything to the broker.  Activation is written to the DB
    immediately so a crash+restart stays blocked.

    Usage
    -----
    - `activate(reason)`  – blocks all future mutations; persists to DB
    - `deactivate()`      – re-enables trading; persists to DB
    - `is_active`         – cheap in-memory check (loaded from DB on init)
    """

    def __init__(self, knowledge: Any, account_id: str) -> None:
        self._knowledge = knowledge
        self._account_id = account_id
        self._active = False
        self._reason: str = ""
        self._activated_at: datetime | None = None
        self._load()

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------


    def set_account_id(self, account_id: str) -> None:
        """Update the account ID and reload persisted state (call after profile loads)."""
        if account_id and account_id != self._account_id:
            self._account_id = account_id
            self._active = False
            self._reason = ""
            self._activated_at = None
            self._load()
    @property
    def is_active(self) -> bool:
        return self._active

    @property
    def reason(self) -> str:
        return self._reason

    @property
    def activated_at(self) -> datetime | None:
        return self._activated_at

    def activate(self, reason: str = "operator_request") -> None:
        if self._active and self._reason == reason:
            return
        self._active = True
        self._reason = reason
        self._activated_at = datetime.now(UTC)
        self._persist()
        _logger.critical("Global kill switch ACTIVATED: %s", reason)

    def deactivate(self) -> None:
        if not self._active:
            return
        self._active = False
        self._reason = ""
        self._activated_at = None
        self._persist()
        _logger.warning("Global kill switch DEACTIVATED; trading re-enabled.")

    def status(self) -> dict[str, object]:
        return {
            "active": self._active,
            "reason": self._reason,
            "activated_at": self._activated_at.isoformat() if self._activated_at else None,
        }

    # ------------------------------------------------------------------
    # Persistence helpers
    # ------------------------------------------------------------------

    def _persist(self) -> None:
        payload: dict[str, object] = {
            "active": self._active,
            "reason": self._reason,
            "activated_at": self._activated_at.isoformat() if self._activated_at else None,
        }
        try:
            self._knowledge.upsert_knowledge(
                CATEGORY,
                KEY,
                payload,
                datetime.now(UTC),
                self._account_id,
            )
        except Exception as error:  # noqa: BLE001
            _logger.error("Kill switch persistence failed: %s", error)

    def _load(self) -> None:
        try:
            payload = self._knowledge.get_knowledge(CATEGORY, KEY, self._account_id)
        except Exception as error:  # noqa: BLE001
            _logger.warning("Kill switch state load failed: %s", error)
            return
        if not isinstance(payload, dict):
            return
        self._active = bool(payload.get("active", False))
        self._reason = str(payload.get("reason") or "")
        raw_at = payload.get("activated_at")
        if raw_at:
            try:
                parsed = datetime.fromisoformat(str(raw_at))
                self._activated_at = parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
            except (TypeError, ValueError):
                pass
        if self._active:
            _logger.warning(
                "Global kill switch restored from persistence (ACTIVE): %s", self._reason
            )
