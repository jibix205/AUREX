import asyncio

from types import SimpleNamespace

from aurex.runtime.telegram_operator import _close_all_positions, _set_risk, _set_strategy


def test_close_all_reports_partial_broker_results():
    class Broker:
        async def close_position(self, ticket):
            return {"accepted": ticket == "101", "message": "market closed"}

    async def run():
        result = await _close_all_positions(Broker(), {"tickets": ["101", "102"]})
        assert result["success"] is False
        assert result["title"] == "Close partially completed"
        assert "Closed 1 of 2" in result["message"]
        assert "#102: market closed" in result["message"]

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
