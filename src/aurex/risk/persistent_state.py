"""Persistent risk state store; daily/weekly/monthly risk counters and peak equity survive restarts."""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

CATEGORY = "persistent_risk_state"
KEY = "counters"
_logger = logging.getLogger("aurex.risk.persistent_state")


class PersistentRiskStateStore:
    """Accumulates real-time risk consumption into DB so restarts do not reset counters.

    The store answers the same fields that `AccountSnapshotProvider` normally
    reads from `HistoricalRiskStateSource`.  By implementing the
    `HistoricalRiskStateSource` Protocol it can be injected directly there.

    Important
    ---------
    - All counters are denominated as *percentages* of account balance.
    - `peak_equity` is tracked separately because it must never go backwards.
    - Calendar reset: daily counter resets when calendar day changes; weekly and
      monthly counters reset when ISO week / calendar month changes.
    - On first startup with an empty store the caller receives
      `None` from `state()` which triggers the existing readiness-check
      failure, forcing the operator to acknowledge the missing history.
    """

    def __init__(
        self,
        knowledge: Any,
        account_id: str,
        *,
        require_seed: bool = True,
        logger: logging.Logger | None = None,
    ) -> None:
        self._knowledge = knowledge
        self._account_id = account_id
        self._require_seed = require_seed
        self._log = logger or _logger
        self._data: dict[str, Any] | None = None
        self._load()

    # ------------------------------------------------------------------
    # HistoricalRiskStateSource Protocol
    # ------------------------------------------------------------------

    async def state(self, account_id: str) -> dict[str, object] | None:
        """Return latest risk counters or None when no seed data exists."""
        if account_id != self._account_id:
            return None
        if self._data is None:
            return None
        self._maybe_reset_calendars()
        return dict(self._data)

    # ------------------------------------------------------------------
    # Mutation helpers called after execution/fill events
    # ------------------------------------------------------------------

    def record_trade_risk(self, risk_percent: Decimal, pnl_percent: Decimal) -> None:
        """Call after every confirmed fill (positive = profit, negative = loss)."""
        self._ensure_loaded()
        if pnl_percent < 0:
            loss = abs(pnl_percent)
            self._data["daily_risk_used_percent"] = (
                Decimal(str(self._data.get("daily_risk_used_percent", 0))) + loss
            )
            self._data["weekly_loss_percent"] = (
                Decimal(str(self._data.get("weekly_loss_percent", 0))) + loss
            )
            self._data["monthly_loss_percent"] = (
                Decimal(str(self._data.get("monthly_loss_percent", 0))) + loss
            )
        self._persist()

    def update_equity(self, equity: Decimal) -> None:
        """Call whenever broker equity is refreshed so peak is never underestimated."""
        self._ensure_loaded()
        current_peak = Decimal(str(self._data.get("peak_equity", 0)))
        if equity > current_peak:
            self._data["peak_equity"] = equity
            self._persist()

    def update_floating_drawdown(self, drawdown_percent: Decimal) -> None:
        self._ensure_loaded()
        self._data["floating_drawdown_percent"] = drawdown_percent
        self._persist()

    def update_positions(self, positions: list[dict[str, Any]]) -> None:
        self._ensure_loaded()
        self._data["positions"] = positions
        self._persist()

    def seed(
        self,
        *,
        peak_equity: Decimal,
        daily_risk_used_percent: Decimal = Decimal(0),
        weekly_loss_percent: Decimal = Decimal(0),
        monthly_loss_percent: Decimal = Decimal(0),
        floating_drawdown_percent: Decimal = Decimal(0),
        positions: list[dict[str, Any]] | None = None,
    ) -> None:
        """Operator-triggered or first-startup seed for an empty store."""
        now = datetime.now(UTC)
        self._data = {
            "peak_equity": str(peak_equity),
            "daily_risk_used_percent": str(daily_risk_used_percent),
            "weekly_loss_percent": str(weekly_loss_percent),
            "monthly_loss_percent": str(monthly_loss_percent),
            "floating_drawdown_percent": str(floating_drawdown_percent),
            "positions": positions or [],
            "seeded_at": now.isoformat(),
            "daily_reset_date": date.today().isoformat(),
            "weekly_reset_week": f"{now.isocalendar().year}-W{now.isocalendar().week:02d}",
            "monthly_reset_month": f"{now.year}-{now.month:02d}",
        }
        self._persist()
        self._log.info("Persistent risk state seeded (peak_equity=%s).", peak_equity)

    def status(self) -> dict[str, object]:
        if self._data is None:
            return {"seeded": False}
        return {"seeded": True, **self._data}

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _ensure_loaded(self) -> None:
        if self._data is None:
            self._data = {
                "peak_equity": "0",
                "daily_risk_used_percent": "0",
                "weekly_loss_percent": "0",
                "monthly_loss_percent": "0",
                "floating_drawdown_percent": "0",
                "positions": [],
                "daily_reset_date": date.today().isoformat(),
                "weekly_reset_week": "",
                "monthly_reset_month": "",
            }

    def _maybe_reset_calendars(self) -> None:
        """Reset time-bounded counters when the calendar boundary has passed."""
        if self._data is None:
            return
        now = datetime.now(UTC)
        today = date.today().isoformat()
        this_week = f"{now.isocalendar().year}-W{now.isocalendar().week:02d}"
        this_month = f"{now.year}-{now.month:02d}"
        changed = False
        if self._data.get("daily_reset_date") != today:
            self._data["daily_risk_used_percent"] = "0"
            self._data["daily_reset_date"] = today
            changed = True
        if self._data.get("weekly_reset_week") != this_week:
            self._data["weekly_loss_percent"] = "0"
            self._data["weekly_reset_week"] = this_week
            changed = True
        if self._data.get("monthly_reset_month") != this_month:
            self._data["monthly_loss_percent"] = "0"
            self._data["monthly_reset_month"] = this_month
            changed = True
        if changed:
            self._persist()

    def _persist(self) -> None:
        if self._data is None:
            return
        try:
            self._knowledge.upsert_knowledge(
                CATEGORY,
                KEY,
                self._data,
                datetime.now(UTC),
                self._account_id,
            )
        except Exception as error:  # noqa: BLE001
            self._log.error("Persistent risk state persistence failed: %s", error)

    def _load(self) -> None:
        try:
            payload = self._knowledge.get_knowledge(CATEGORY, KEY, self._account_id)
        except Exception as error:  # noqa: BLE001
            self._log.warning("Persistent risk state load failed: %s", error)
            return
        if isinstance(payload, dict):
            self._data = payload
            self._log.info("Persistent risk state restored from database.")
