"""Tests for ReconciliationBarrier and ReconciliationService.

Covers:
* Barrier starts armed (blocked).
* Successful reconciliation clears the barrier.
* Failed reconciliation keeps the barrier armed.
* Repeated failures re-arm the barrier and block new orders.
* RecoveryEngine.reconcile() calls barrier.evaluate().
* ReconciliationService.run_startup() returns True only when cleared.
* ReconciliationService.run_cycle() skips overlapping calls.
"""
from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from aurex.recovery.reconciliation_barrier import ReconciliationBarrier
from aurex.recovery.reconciliation_service import ReconciliationService
from aurex.recovery.models import ReconciliationReport
from aurex.recovery.engine import RecoveryEngine
from aurex.recovery.reconciler import RecoveryReconciler


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _report(*, missing_pos=(), missing_ord=(), unexpected_pos=(), unexpected_ord=()):
    return ReconciliationReport(
        timestamp=datetime.now(UTC),
        account_id="test_account",
        missing_positions=missing_pos,
        missing_orders=missing_ord,
        unexpected_positions=unexpected_pos,
        unexpected_orders=unexpected_ord,
    )


def _clean_report():
    return _report()


def _dirty_report():
    return _report(missing_pos=("pos_1",))


def _mock_engine(report: ReconciliationReport):
    """Return a RecoveryEngine whose reconcile() coroutine returns ``report``."""
    engine = MagicMock(spec=RecoveryEngine)
    engine.reconcile = AsyncMock(return_value=report)
    return engine


def _service(barrier: ReconciliationBarrier, report: ReconciliationReport, max_failures: int = 3):
    engine = _mock_engine(report)
    svc = ReconciliationService(
        engine=engine,
        reconciler=MagicMock(spec=RecoveryReconciler),
        adapter=MagicMock(),
        position_manager=MagicMock(),
        account_id="test_account",
        barrier=barrier,
        max_consecutive_failures=max_failures,
    )
    return svc, engine


# ---------------------------------------------------------------------------
# ReconciliationBarrier unit tests
# ---------------------------------------------------------------------------

class TestReconciliationBarrier:
    def test_starts_armed(self):
        """Barrier must be armed (blocked) at construction time."""
        b = ReconciliationBarrier()
        assert not b.cleared
        assert b.failure_reason

    def test_clears_on_clean_report(self):
        b = ReconciliationBarrier()
        result = b.evaluate(_clean_report())
        assert result is True
        assert b.cleared

    def test_remains_armed_on_missing_positions(self):
        b = ReconciliationBarrier()
        result = b.evaluate(_dirty_report())
        assert result is False
        assert not b.cleared

    def test_remains_armed_on_missing_orders(self):
        b = ReconciliationBarrier()
        result = b.evaluate(_report(missing_ord=("ord_1",)))
        assert result is False
        assert not b.cleared

    def test_unexpected_positions_within_tolerance_passes(self):
        b = ReconciliationBarrier(tolerance=1)
        result = b.evaluate(_report(unexpected_pos=("ext_1",)))
        assert result is True
        assert b.cleared

    def test_unexpected_positions_exceed_tolerance_blocks(self):
        b = ReconciliationBarrier(tolerance=0)
        result = b.evaluate(_report(unexpected_pos=("ext_1",)))
        assert result is False
        assert not b.cleared

    def test_arm_re_blocks_cleared_barrier(self):
        b = ReconciliationBarrier()
        b.evaluate(_clean_report())
        assert b.cleared
        b.arm("network_interruption")
        assert not b.cleared
        assert b.failure_reason == "network_interruption"

    def test_status_dict(self):
        b = ReconciliationBarrier()
        b.evaluate(_clean_report())
        s = b.status()
        assert s["cleared"] is True
        assert s["cleared_at"] is not None

    def test_cleared_at_set_only_on_success(self):
        b = ReconciliationBarrier()
        b.evaluate(_dirty_report())
        assert b.status()["cleared_at"] is None


# ---------------------------------------------------------------------------
# ReconciliationService tests
# ---------------------------------------------------------------------------

class TestReconciliationService:
    @pytest.mark.asyncio
    async def test_run_startup_returns_true_on_clean(self):
        barrier = ReconciliationBarrier()
        svc, engine = _service(barrier, _clean_report())
        result = await svc.run_startup()
        assert result is True
        assert barrier.cleared
        assert svc.consecutive_failures == 0
        assert svc.last_success_at is not None

    @pytest.mark.asyncio
    async def test_run_startup_returns_false_on_mismatch(self):
        barrier = ReconciliationBarrier()
        svc, engine = _service(barrier, _dirty_report())
        result = await svc.run_startup()
        assert result is False
        assert not barrier.cleared
        assert svc.consecutive_failures == 1

    @pytest.mark.asyncio
    async def test_run_cycle_clears_barrier(self):
        barrier = ReconciliationBarrier()
        svc, _ = _service(barrier, _clean_report())
        await svc.run_cycle()
        assert barrier.cleared

    @pytest.mark.asyncio
    async def test_run_cycle_increments_failures_on_mismatch(self):
        barrier = ReconciliationBarrier()
        svc, _ = _service(barrier, _dirty_report())
        await svc.run_cycle()
        assert svc.consecutive_failures == 1

    @pytest.mark.asyncio
    async def test_consecutive_failures_rearm_barrier(self):
        """After max_consecutive_failures, barrier is forcibly re-armed."""
        barrier = ReconciliationBarrier()
        svc, _ = _service(barrier, _dirty_report(), max_failures=3)
        for _ in range(3):
            await svc.run_cycle()
        assert not barrier.cleared
        assert svc.consecutive_failures >= 3

    @pytest.mark.asyncio
    async def test_successful_cycle_resets_failure_counter(self):
        barrier = ReconciliationBarrier()
        svc, engine = _service(barrier, _dirty_report(), max_failures=5)
        await svc.run_cycle()
        assert svc.consecutive_failures == 1
        # swap to clean report
        engine.reconcile = AsyncMock(return_value=_clean_report())
        await svc.run_cycle()
        assert svc.consecutive_failures == 0
        assert barrier.cleared

    @pytest.mark.asyncio
    async def test_run_cycle_skips_overlapping_call(self):
        """run_cycle must not overlap; a second concurrent call returns immediately."""
        barrier = ReconciliationBarrier()
        call_count = 0
        event = asyncio.Event()

        async def slow_reconcile(*_args, **_kwargs):
            nonlocal call_count
            call_count += 1
            await event.wait()
            return _clean_report()

        engine = MagicMock(spec=RecoveryEngine)
        engine.reconcile = slow_reconcile
        svc = ReconciliationService(
            engine=engine,
            reconciler=MagicMock(),
            adapter=MagicMock(),
            position_manager=MagicMock(),
            account_id="acct",
            barrier=barrier,
        )
        t1 = asyncio.create_task(svc.run_cycle())
        await asyncio.sleep(0)   # let t1 start
        await svc.run_cycle()    # should return immediately (overlap guard)
        event.set()
        await t1
        assert call_count == 1   # only one call despite two run_cycle invocations

    @pytest.mark.asyncio
    async def test_engine_exception_increments_failure(self):
        """Engine-level exception counts as a failure."""
        barrier = ReconciliationBarrier()
        engine = MagicMock(spec=RecoveryEngine)
        engine.reconcile = AsyncMock(side_effect=RuntimeError("broker timeout"))
        svc = ReconciliationService(
            engine=engine,
            reconciler=MagicMock(),
            adapter=MagicMock(),
            position_manager=MagicMock(),
            account_id="acct",
            barrier=barrier,
        )
        await svc.run_cycle()
        assert svc.consecutive_failures == 1

    def test_status_dict(self):
        barrier = ReconciliationBarrier()
        svc, _ = _service(barrier, _clean_report())
        s = svc.status()
        assert "barrier_cleared" in s
        assert "consecutive_failures" in s


# ---------------------------------------------------------------------------
# RecoveryEngine.reconcile() typing and barrier integration
# ---------------------------------------------------------------------------

class TestRecoveryEngineReconcile:
    @pytest.mark.asyncio
    async def test_reconcile_calls_barrier_evaluate(self):
        """engine.reconcile() must call barrier.evaluate(report)."""
        from aurex.intelligence import EventBus
        from aurex.observability import MetricsRegistry

        events = EventBus()
        knowledge = MagicMock()
        knowledge.upsert_knowledge = MagicMock()
        metrics = MetricsRegistry()
        engine = RecoveryEngine({}, events, knowledge, metrics)

        reconciler = MagicMock(spec=RecoveryReconciler)
        reconciler.reconcile = AsyncMock(return_value=_clean_report())

        barrier = ReconciliationBarrier()
        assert not barrier.cleared

        await engine.reconcile(
            reconciler=reconciler,
            adapter=MagicMock(),
            position_manager=MagicMock(),
            account_id="acct",
            correlation_id="corr_1",
            barrier=barrier,
        )
        assert barrier.cleared

    @pytest.mark.asyncio
    async def test_reconcile_without_barrier_does_not_raise(self):
        """Callers that omit barrier must not encounter a TypeError."""
        from aurex.intelligence import EventBus
        from aurex.observability import MetricsRegistry

        events = EventBus()
        knowledge = MagicMock()
        knowledge.upsert_knowledge = MagicMock()
        metrics = MetricsRegistry()
        engine = RecoveryEngine({}, events, knowledge, metrics)

        reconciler = MagicMock(spec=RecoveryReconciler)
        clean = ReconciliationReport(
            timestamp=datetime.now(UTC),
            account_id="acct",
        )
        reconciler.reconcile = AsyncMock(return_value=clean)

        report = await engine.reconcile(
            reconciler=reconciler,
            adapter=MagicMock(),
            position_manager=MagicMock(),
            account_id="acct",
            correlation_id="corr_2",
        )
        assert report.account_id == "acct"
