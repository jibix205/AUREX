import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

from aurex.core.utilities.identifiers import new_correlation_id
from aurex.execution import ExecutionResult, ExecutionStatus
from aurex.runtime.telegram_operator import (
    _close_all_positions,
    _close_position,
    _set_risk,
    _set_strategy,
)


def test_close_all_reports_partial_broker_results():
    class Execution:
        async def close(self, account_id, ticket, correlation_id, mutation_id=None):
            status = ExecutionStatus.CLOSED if ticket == "101" else ExecutionStatus.REJECTED
            return ExecutionResult(
                execution_id=new_correlation_id(),
                status=status,
                timestamp=datetime.now(UTC),
                position_id=ticket,
                latency_ms=0,
                broker_response={"message": "market closed"} if ticket == "102" else {},
            )

    async def run():
        result = await _close_all_positions(Execution(), "demo", {"tickets": ["101", "102"]})
        assert result["success"] is False
        assert result["title"] == "Close partially completed"
        assert "Closed 1 of 2" in result["message"]
        assert "#102: market closed" in result["message"]

    asyncio.run(run())


def test_telegram_close_uses_execution_gateway_and_idempotency_key():
    class RawBroker:
        close_position_calls = 0

        async def close_position(self, ticket):
            self.close_position_calls += 1
            return {"accepted": True}

    class Execution:
        def __init__(self):
            self.calls = []

        async def close(self, account_id, ticket, correlation_id, mutation_id=None):
            self.calls.append((account_id, ticket, correlation_id, mutation_id))
            return ExecutionResult(
                execution_id=new_correlation_id(),
                status=ExecutionStatus.CLOSED,
                timestamp=datetime.now(UTC),
                position_id=ticket,
                latency_ms=0,
                broker_response={"message": "closed through gateway"},
            )

    async def run():
        broker = RawBroker()
        execution = Execution()
        result = await _close_position(
            execution,
            "demo",
            {"ticket": "101", "idempotency_key": "confirm-1"},
        )
        assert result["success"] is True
        assert execution.calls == [("demo", "101", "confirm-1", "confirm-1")]
        assert broker.close_position_calls == 0

    asyncio.run(run())


def test_risk_and_strategy_controls_update_existing_runtime_services():
    class RiskEditor:
        def update(self, changes):
            return SimpleNamespace(
                risk_policy=SimpleNamespace(risk_per_trade_percent=changes["risk_per_trade_percent"])
            )

    assert _set_risk(RiskEditor(), {"risk_percent": "1.5"})["success"] is True
    assert _set_risk(RiskEditor(), {"risk_percent": "9"})["success"] is False

    class Registry:
        def __init__(self):
            self.state = None
            self.item = SimpleNamespace(manifest=SimpleNamespace(plugin_id="momentum"))

        def installed(self): return (self.item,)
        def enable(self, plugin_id): self.state = ("enabled", plugin_id)
        def disable(self, plugin_id): self.state = ("disabled", plugin_id)

    class Editor:
        current_profile = SimpleNamespace(
            enabled_strategy_plugins=("momentum",), disabled_strategies=(), maximum_enabled_strategies=0
        )

        def update(self, changes):
            self.changes = changes

    registry, editor = Registry(), Editor()
    result = _set_strategy(registry, editor, {"strategy_id": "momentum"}, False)
    assert result["success"] is True and registry.state == ("disabled", "momentum")
    assert editor.changes["disabled_strategies"] == ("momentum",)
