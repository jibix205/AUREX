from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from aurex.recovery.reconciliation_barrier import ReconciliationBarrier
from aurex.runtime.readiness import (
    ReadinessCheck,
    RuntimeReadinessReport,
    RuntimeReadinessValidator,
)


def test_readiness_report_monitoring_when_pipeline_is_blocked():
    report = RuntimeReadinessReport((ReadinessCheck('profile', False, 'missing'),), True, False)
    assert 'Monitoring Mode' in report.render()


@pytest.mark.asyncio
async def test_armed_reconciliation_barrier_blocks_pipeline_readiness():
    class Broker:
        is_connected = False

    class Strategies:
        def enabled(self):
            return ()

    barrier = ReconciliationBarrier()
    validator = RuntimeReadinessValidator(Broker(), None, Strategies(), None, object(), False, barrier)
    report = await validator.validate()
    check = next(item for item in report.checks if item.name == "Reconciliation barrier")
    assert check.passed is False
    assert report.pipeline_allowed is False

    barrier.evaluate(
        SimpleNamespace(
            timestamp=datetime.now(UTC),
            account_id="test",
            missing_positions=(),
            missing_orders=(),
            unexpected_positions=(),
            unexpected_orders=(),
        )
    )
    report = await validator.validate()
    check = next(item for item in report.checks if item.name == "Reconciliation barrier")
    assert check.passed is True
