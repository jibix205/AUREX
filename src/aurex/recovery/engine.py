from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from time import perf_counter
from typing import TYPE_CHECKING

from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry
from aurex.recovery.models import ReconciliationReport, RecoveryRequest, RecoveryResult, RecoveryStatus
from aurex.recovery.policies import RecoveryPolicy

if TYPE_CHECKING:
    from aurex.recovery.reconciliation_barrier import ReconciliationBarrier
    from aurex.recovery.reconciler import RecoveryReconciler
    from aurex.execution.position_manager import PositionManager


class RecoveryEngine:
    def __init__(
        self,
        handlers: dict[str, Callable[[], Awaitable[None]]],
        events: EventBus,
        knowledge: KnowledgeBaseRepository,
        metrics: MetricsRegistry,
        policy: RecoveryPolicy = RecoveryPolicy(),
    ) -> None:
        self.handlers = handlers
        self.events = events
        self.knowledge = knowledge
        self.metrics = metrics
        self.policy = policy
        self._running: set[tuple[str, str]] = set()

    async def reconcile(
        self,
        reconciler: RecoveryReconciler,
        adapter: object,
        position_manager: PositionManager,
        account_id: str,
        correlation_id: str,
        barrier: ReconciliationBarrier | None = None,
    ) -> ReconciliationReport:
        """Non-mutating reconciliation via public adapter/manager APIs.

        Evaluates the supplied ``barrier`` when provided; callers that do not
        yet supply a barrier remain unaffected.
        """
        report: ReconciliationReport = await reconciler.reconcile(adapter, position_manager, account_id)
        self.knowledge.upsert_knowledge(
            "reconciliation_history",
            new_correlation_id(),
            report.model_dump(mode="json"),
            report.timestamp,
            account_id,
            correlation_id,
        )
        self.metrics.increment("reconciliation.count")
        self.metrics.gauge(
            "reconciliation.position_mismatch",
            len(report.missing_positions) + len(report.unexpected_positions),
        )
        self.metrics.gauge(
            "reconciliation.order_mismatch",
            len(report.missing_orders) + len(report.unexpected_orders),
        )
        if barrier is not None:
            barrier.evaluate(report)
        await self.events.publish(
            DomainEvent(
                event_id=new_correlation_id(),
                event_type=EventType.RECOVERY_RECONCILED,
                occurred_at=report.timestamp,
                correlation_id=correlation_id,
                account_id=account_id,
                payload=report.model_dump(mode="json"),
            )
        )
        return report

    async def recover(self, request: RecoveryRequest, account_id: str | None = None) -> RecoveryResult:
        key = (request.component, request.recommended_action)
        now = datetime.now(UTC)
        if key in self._running:
            return await self._finish(request, RecoveryStatus.SKIPPED, False, "Duplicate recovery already running.", 0, now, account_id)
        handler = self.handlers.get(request.component)
        if handler is None:
            return await self._finish(request, RecoveryStatus.SKIPPED, False, "No public recovery handler registered.", 0, now, account_id)
        self._running.add(key)
        await self._event(EventType.RECOVERY_STARTED, request, account_id, {})
        try:
            for retry in range(self.policy.max_retries + 1):
                started = perf_counter()
                try:
                    await asyncio.wait_for(handler(), timeout=self.policy.timeout_seconds)
                    return await self._finish(request, RecoveryStatus.COMPLETED, True, "Recovery handler completed.", retry, now, account_id, (perf_counter() - started) * 1000)
                except TimeoutError:
                    if retry >= self.policy.max_retries:
                        return await self._finish(request, RecoveryStatus.FAILED, False, "Recovery timed out.", retry, now, account_id, (perf_counter() - started) * 1000, EventType.RECOVERY_TIMEOUT)
                except Exception as error:
                    if retry >= self.policy.max_retries:
                        return await self._finish(request, RecoveryStatus.FAILED, False, str(error), retry, now, account_id, (perf_counter() - started) * 1000)
                self.metrics.increment("recovery.retry")
                await self._event(EventType.RECOVERY_RETRY, request, account_id, {"retry": retry + 1})
                await asyncio.sleep(self.policy.cooldown.total_seconds() * (self.policy.backoff_multiplier ** retry))
        finally:
            self._running.discard(key)
        # Unreachable — all paths return inside the loop; mypy/pyright compat.
        return await self._finish(request, RecoveryStatus.FAILED, False, "Unexpected loop exit.", 0, now, account_id)

    async def _finish(
        self,
        r: RecoveryRequest,
        status: RecoveryStatus,
        success: bool,
        message: str,
        retry: int,
        started: datetime,
        account: str | None,
        duration: float = 0,
        event: EventType | None = None,
    ) -> RecoveryResult:
        out = RecoveryResult(
            recovery_id=new_correlation_id(),
            status=status,
            action=r.recommended_action,
            component=r.component,
            started_at=started,
            completed_at=datetime.now(UTC),
            duration_ms=duration,
            success=success,
            message=message,
            retry_count=retry,
        )
        self.knowledge.upsert_knowledge("recovery_result", out.recovery_id, out.model_dump(mode="json"), out.completed_at, account, r.correlation_id)
        self.knowledge.upsert_knowledge("recovery_history", out.recovery_id, out.model_dump(mode="json"), out.completed_at, account, r.correlation_id)
        self.metrics.increment("recovery.count")
        self.metrics.increment("recovery.success" if success else "recovery.failure")
        self.metrics.gauge("recovery.duration_ms", duration)
        _status_event_map = {
            RecoveryStatus.COMPLETED: EventType.RECOVERY_COMPLETED,
            RecoveryStatus.FAILED: EventType.RECOVERY_FAILED,
            RecoveryStatus.SKIPPED: EventType.RECOVERY_SKIPPED,
        }
        await self._event(event or _status_event_map[status], r, account, {"status": status, "message": message})
        return out

    async def _event(self, kind: EventType, r: RecoveryRequest, account: str | None, payload: dict[str, object]) -> None:
        await self.events.publish(DomainEvent(
            event_id=new_correlation_id(),
            event_type=kind,
            occurred_at=datetime.now(UTC),
            correlation_id=r.correlation_id,
            account_id=account,
            payload={"component": r.component, "action": r.recommended_action, **payload},
        ))
