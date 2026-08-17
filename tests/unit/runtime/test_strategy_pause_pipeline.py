import asyncio
from types import SimpleNamespace

from aurex.core.contracts.strategy import TradeProposal
from aurex.runtime.trading_pipeline import RuntimeTradingPipeline


class Events:
    def __init__(self):
        self.items = []

    async def publish(self, event):
        self.items.append(event)


class Plugin:
    def __init__(self, strategy_id):
        self.strategy_id = strategy_id
        self.evaluations = 0

    async def evaluate(self, context):
        self.evaluations += 1
        return [
            TradeProposal(
                strategy_id=self.strategy_id,
                symbol="XAUUSDC",
                direction="BUY",
                rationale="independent setup",
                confidence_hint=0.8,
            )
        ]


class Plugins:
    def __init__(self, *plugins):
        self.records = tuple(SimpleNamespace(plugin=plugin) for plugin in plugins)

    def enabled(self):
        return self.records


class PassThrough:
    def coordinate(self, proposals):
        return SimpleNamespace(accepted_proposals=proposals)

    def evaluate(self, proposals):
        return SimpleNamespace(accepted_proposals=proposals)


class Guard:
    def refresh(self):
        return ()

    def is_paused(self, strategy_id):
        return strategy_id == "paused"


class Execution:
    def __init__(self):
        self.strategies = []

    async def execute(self, proposal):
        self.strategies.append(proposal.strategy_id)
        return SimpleNamespace(
            status="open",
            execution_id=f"execution-{proposal.strategy_id}",
        )


def test_paused_strategy_is_isolated_while_other_strategies_execute_independently():
    async def run():
        paused = Plugin("paused")
        trend = Plugin("trend")
        structure = Plugin("structure")
        execution = Execution()
        pipeline = RuntimeTradingPipeline(
            Plugins(paused, trend, structure),
            PassThrough(),
            PassThrough(),
            PassThrough(),
            SimpleNamespace(
                evaluate=lambda *args: asyncio.sleep(0, result=SimpleNamespace(accepted=True))
            ),
            SimpleNamespace(
                evaluate=lambda *args: asyncio.sleep(0, result=SimpleNamespace(approved=True))
            ),
            execution,
            lambda *args: asyncio.sleep(0, result={"correlation_id": "cycle"}),
            lambda *args: ("request", "account", "policy"),
            lambda proposal, *args: proposal,
            Events(),
            strategy_guard=Guard(),
        )

        result = await pipeline.run()

        assert paused.evaluations == 0
        assert trend.evaluations == structure.evaluations == 1
        assert execution.strategies == ["trend", "structure"]
        assert len(result.executions) == 2
        assert pipeline.last_temporarily_paused == ("paused",)

    asyncio.run(run())
