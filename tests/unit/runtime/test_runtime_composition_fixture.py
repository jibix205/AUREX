import asyncio
from decimal import Decimal

from runtime_composition_fixture import (
    RejectingAI,
    RuntimeCompositionFixture,
    StrategyPlugin,
)

from aurex.risk import RiskPolicy


def test_fixture_plugin_discovery_enablement_and_xau_paper_cycle(tmp_path):
    async def run():
        fixture = RuntimeCompositionFixture(tmp_path, "XAUUSDC")
        discovery = await fixture.discover_plugins(fixture.plugins("strategy-a", "strategy-b"), ("strategy-b",))
        assert discovery.report.enabled == ("strategy-b",)
        pipeline = await fixture.pipeline(fixture.plugins("strategy-a"), ("strategy-a",))
        result = await pipeline.run()
        assert len(result.proposals) == 1
        assert len(result.executions) == 1
        assert result.executions[0].status == "open"
        assert fixture.broker.place_order_calls == 0
        assert "runtime.pipeline.execution_complete" in fixture.event_log
        assert fixture.metrics.snapshot()["pipeline_runs"] == 1

    asyncio.run(run())


def test_fixture_btc_paper_cycle_and_multiple_strategies(tmp_path):
    async def run():
        fixture = RuntimeCompositionFixture(tmp_path, "BTCUSDC")
        plugins = fixture.plugins("btc-a", "btc-b")
        pipeline = await fixture.pipeline(plugins, ("btc-a", "btc-b"))
        result = await pipeline.run()
        assert tuple(proposal.strategy_id for proposal in result.proposals) == ("btc-a", "btc-b")
        assert len(result.executions) == 2
        assert fixture.broker.place_order_calls == 0

    asyncio.run(run())


def test_fixture_ai_and_risk_rejections_short_circuit_execution(tmp_path):
    async def run():
        ai_fixture = RuntimeCompositionFixture(tmp_path / "ai", "XAUUSDC")
        ai_result = await (await ai_fixture.pipeline(ai=RejectingAI())).run()
        assert ai_result.executions == ()

        risk_fixture = RuntimeCompositionFixture(tmp_path / "risk", "XAUUSDC")
        risk_result = await (
            await risk_fixture.pipeline(policy=RiskPolicy(max_spread=Decimal("0.00001")))
        ).run()
        assert risk_result.executions == ()
        assert risk_result.risk_approved == ()

    asyncio.run(run())


def test_fixture_coordinator_rejection_scheduler_lifecycle_and_event_order(tmp_path):
    async def run():
        fixture = RuntimeCompositionFixture(tmp_path, "XAUUSDC")
        duplicate = (
            StrategyPlugin("duplicate-a", "XAUUSDC", priority=1),
            StrategyPlugin("duplicate-b", "XAUUSDC", priority=2),
            StrategyPlugin("duplicate-c", "XAUUSDC", priority=3),
        )
        pipeline = await fixture.pipeline(duplicate, tuple(plugin.strategy_id for plugin in duplicate))
        result = await pipeline.run()
        assert len(result.proposals) == 3
        assert len(result.coordinated) == 2

        async def handler():
            await pipeline.run()

        from aurex.scheduler import SchedulerJob

        await fixture.scheduler.register(SchedulerJob(job_id="acceptance", job_name="Acceptance", category="test"), handler)
        await fixture.scheduler.start()
        first = await fixture.scheduler.run_due()
        await fixture.scheduler.stop()
        await fixture.scheduler.start()
        second = await fixture.scheduler.trigger("acceptance")
        await fixture.scheduler.stop()
        assert first[0].success and second.success
        assert fixture.event_log.index("runtime.pipeline.started") < fixture.event_log.index("runtime.pipeline.finished")
        assert fixture.metrics.snapshot()["scheduler.completed"] >= 2

    asyncio.run(run())


def test_fixture_paper_terminal_replay_and_graceful_shutdown(tmp_path):
    async def run():
        fixture = RuntimeCompositionFixture(tmp_path, "XAUUSDC")
        await fixture.close_paper_trade(fixture.paper, "take_profit")
        assert fixture.paper.performance_service.historical_snapshot().performances[0].winning_trades == 1

        replay = RuntimeCompositionFixture(tmp_path / "replay", "XAUUSDC")
        replay.paper = replay.paper.__class__(
            paper_adapter=replay.paper.paper_adapter,
            execution=replay.paper.execution,
            tracker=replay.paper.tracker,
            outcome_publisher=replay.paper.outcome_publisher,
            performance_storage=fixture.paper.performance_storage,
            performance_repository=fixture.paper.performance_repository,
            performance_service=fixture.paper.performance_service,
            performance_subscriber=replay.paper.performance_subscriber,
            adaptive=replay.paper.adaptive,
            notification_subscriber=None,
            metrics=replay.paper.metrics,
        )
        assert replay.paper.performance_storage.load_trade_outcomes()[0].trade.outcome == "take_profit"

        await fixture.scheduler.start()
        await fixture.scheduler.stop()
        snapshot = await fixture.scheduler.snapshot()
        assert snapshot.scheduler_state == "stopped"

    asyncio.run(run())
