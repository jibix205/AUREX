"""Startup and continuous reconciliation service.

Wires the RecoveryEngine, RecoveryReconciler, broker adapter, position manager,
and ReconciliationBarrier together.  The service exposes:

* ``run_startup()``  — one-shot blocking reconciliation on boot.
* ``run_cycle()``    — a no-overlap, timeout-aware callable suitable for
                       direct registration as a ``RuntimeScheduler`` job handler.

Consecutive failure tracking:
* Each failed cycle increments ``consecutive_failures``.
* A successful cycle resets the counter.
* When ``max_consecutive_failures`` is exceeded, the barrier is re-armed to
  prevent unsafe automated trading until the next successful cycle.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

from aurex.core.utilities.identifiers import new_correlation_id
from aurex.recovery.engine import RecoveryEngine
from aurex.recovery.reconciler import RecoveryReconciler
from aurex.recovery.reconciliation_barrier import ReconciliationBarrier

_logger = logging.getLogger("aurex.recovery.reconciliation_service")


class ReconciliationService:
    """Startup + scheduled reconciliation with consecutive-failure tracking."""

    DEFAULT_TIMEOUT_SECONDS: float = 30.0
    DEFAULT_MAX_CONSECUTIVE_FAILURES: int = 3

    def __init__(
        self,
        engine: RecoveryEngine,
        reconciler: RecoveryReconciler,
        adapter: object,
        position_manager: object,
        account_id: str,
        barrier: ReconciliationBarrier,
        *,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        max_consecutive_failures: int = DEFAULT_MAX_CONSECUTIVE_FAILURES,
        logger: logging.Logger | None = None,
    ) -> None:
        self._engine = engine
        self._reconciler = reconciler
        self._adapter = adapter
        self._position_manager = position_manager
        self._account_id = account_id
        self._barrier = barrier
        self._timeout = timeout_seconds
        self._max_consecutive_failures = max_consecutive_failures
        self._log = logger or _logger

        self.consecutive_failures: int = 0
        self.last_success_at: datetime | None = None
        self.last_failure_at: datetime | None = None
        self._running: bool = False  # no-overlap guard

    # ------------------------------------------------------------------
    # Public interface
    # ------------------------------------------------------------------

    async def run_startup(self) -> bool:
        """Perform blocking startup reconciliation; returns True when barrier is cleared."""
        self._log.info("Startup reconciliation starting for account %s.", self._account_id)
        success = await self._do_reconcile(correlation_id=new_correlation_id())
        if success:
            self._log.info("Startup reconciliation PASSED — barrier cleared.")
        else:
            self._log.error(
                "Startup reconciliation FAILED — barrier remains armed. %s",
                self._barrier.failure_reason,
            )
        return success

    async def run_cycle(self) -> None:
        """Scheduled reconciliation cycle; skips if a cycle is already running."""
        if self._running:
            self._log.debug("Reconciliation cycle skipped — previous cycle still active.")
            return
        self._running = True
        try:
            await asyncio.wait_for(
                self._do_reconcile(correlation_id=new_correlation_id()),
                timeout=self._timeout,
            )
        except TimeoutError:
            self.consecutive_failures += 1
            self.last_failure_at = datetime.now(UTC)
            self._log.error(
                "Reconciliation cycle timed out after %.1fs (consecutive failures: %d).",
                self._timeout,
                self.consecutive_failures,
            )
            self._check_failure_threshold()
        except Exception:
            self.consecutive_failures += 1
            self.last_failure_at = datetime.now(UTC)
            self._log.exception(
                "Reconciliation cycle raised an unexpected error (consecutive failures: %d).",
                self.consecutive_failures,
            )
            self._check_failure_threshold()
        finally:
            self._running = False

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _do_reconcile(self, *, correlation_id: str) -> bool:
        """Run one reconcile pass; returns True when barrier is cleared.

        The returned ``ReconciliationReport`` is evaluated directly against the
        barrier so the outcome is authoritative even when the engine is stubbed
        in tests (idempotent if the real engine already called evaluate).
        """
        try:
            report = await self._engine.reconcile(
                self._reconciler,
                self._adapter,
                self._position_manager,
                self._account_id,
                correlation_id,
                self._barrier,
            )
        except Exception:
            self.consecutive_failures += 1
            self.last_failure_at = datetime.now(UTC)
            self._log.exception("Reconciliation error (consecutive failures: %d).", self.consecutive_failures)
            self._check_failure_threshold()
            return False

        # Evaluate directly — idempotent if engine already called barrier.evaluate().
        self._barrier.evaluate(report)

        if self._barrier.cleared:
            self.consecutive_failures = 0
            self.last_success_at = datetime.now(UTC)
            return True

        # Barrier evaluated but not cleared (mismatches found).
        self.consecutive_failures += 1
        self.last_failure_at = datetime.now(UTC)
        self._log.warning(
            "Reconciliation barrier armed after evaluation (consecutive failures: %d). Reason: %s",
            self.consecutive_failures,
            self._barrier.failure_reason,
        )
        self._check_failure_threshold()
        return False

    def _check_failure_threshold(self) -> None:
        """Re-arm barrier when consecutive failures exceed the threshold."""
        if self.consecutive_failures >= self._max_consecutive_failures:
            reason = (
                f"reconciliation_consecutive_failures={self.consecutive_failures}"
                f" (threshold={self._max_consecutive_failures})"
            )
            self._barrier.arm(reason)
            self._log.critical(
                "Reconciliation barrier re-armed after %d consecutive failures — "
                "automated trading blocked until next successful reconciliation.",
                self.consecutive_failures,
            )

    def status(self) -> dict[str, object]:
        """Operator-facing status dict."""
        return {
            "barrier_cleared": self._barrier.cleared,
            "failure_reason": self._barrier.failure_reason,
            "consecutive_failures": self.consecutive_failures,
            "last_success_at": self.last_success_at.isoformat() if self.last_success_at else None,
            "last_failure_at": self.last_failure_at.isoformat() if self.last_failure_at else None,
        }
