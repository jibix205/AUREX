"""Startup reconciliation barrier; blocks the trading pipeline until reconciliation passes."""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

_logger = logging.getLogger("aurex.recovery.reconciliation_barrier")


class ReconciliationBarrier:
    """Fail-closed gate that must be cleared before the pipeline is allowed to run.

    The barrier is cleared by a successful `reconcile()` call that finds no
    mismatches (or only unexpected broker positions that are safe to accept).
    It can be re-armed at any time (e.g. after a network interruption).

    Continuous reconciliation failures re-arm the barrier automatically.
    """

    def __init__(self, *, tolerance: int = 0, logger: logging.Logger | None = None) -> None:
        """
        Parameters
        ----------
        tolerance:
            Maximum number of unexpected broker positions that are accepted
            without blocking (e.g. positions opened outside AUREX).  Missing
            local positions always block (they indicate a state corruption).
        """
        self._tolerance = tolerance
        self._log = logger or _logger
        self._cleared = False
        self._last_report: dict[str, Any] | None = None
        self._cleared_at: datetime | None = None
        self._failure_reason: str = "Not yet reconciled."

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    @property
    def cleared(self) -> bool:
        """True only after a successful reconciliation; safe for pipeline gate."""
        return self._cleared

    @property
    def failure_reason(self) -> str:
        return self._failure_reason

    def evaluate(self, report: Any) -> bool:
        """
        Evaluate a ReconciliationReport and clear or arm the barrier.

        Returns True when the barrier is cleared (pipeline may run).
        """
        missing_pos = tuple(getattr(report, "missing_positions", ()))
        missing_ord = tuple(getattr(report, "missing_orders", ()))
        unexpected_pos = tuple(getattr(report, "unexpected_positions", ()))
        unexpected_ord = tuple(getattr(report, "unexpected_orders", ()))

        self._last_report = {
            "timestamp": getattr(report, "timestamp", datetime.now(UTC)).isoformat(),
            "account_id": getattr(report, "account_id", ""),
            "missing_positions": list(missing_pos),
            "missing_orders": list(missing_ord),
            "unexpected_positions": list(unexpected_pos),
            "unexpected_orders": list(unexpected_ord),
        }

        blocking_issues: list[str] = []

        if missing_pos:
            blocking_issues.append(
                f"missing_positions={list(missing_pos)}"
            )
        if missing_ord:
            blocking_issues.append(
                f"missing_orders={list(missing_ord)}"
            )
        if len(unexpected_pos) > self._tolerance:
            blocking_issues.append(
                f"unexpected_positions={list(unexpected_pos)} exceeds tolerance={self._tolerance}"
            )
        if len(unexpected_ord) > self._tolerance:
            blocking_issues.append(
                f"unexpected_orders={list(unexpected_ord)} exceeds tolerance={self._tolerance}"
            )

        if blocking_issues:
            self._cleared = False
            self._failure_reason = "Reconciliation blocked: " + "; ".join(blocking_issues)
            self._log.error(
                "Reconciliation barrier ARMED — pipeline blocked. %s", self._failure_reason
            )
            return False

        self._cleared = True
        self._cleared_at = datetime.now(UTC)
        self._failure_reason = ""
        self._log.info(
            "Reconciliation barrier CLEARED at %s.", self._cleared_at.isoformat()
        )
        return True

    def arm(self, reason: str = "manually_rearmed") -> None:
        """Re-arm the barrier (e.g. after a network interruption)."""
        self._cleared = False
        self._failure_reason = reason
        self._log.warning("Reconciliation barrier ARMED: %s", reason)

    def status(self) -> dict[str, object]:
        return {
            "cleared": self._cleared,
            "failure_reason": self._failure_reason,
            "cleared_at": self._cleared_at.isoformat() if self._cleared_at else None,
            "last_report": self._last_report,
        }
