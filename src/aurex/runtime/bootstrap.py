"""Dependency-injected live runtime composition.

This module is intentionally the only new composition layer. It does not alter
any domain module and does not embed trading decisions.
"""
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from aurex.ai import DeterministicAIDecisionEngine
from aurex.core.config import ConfigurationManager
from aurex.execution import UniversalExecutionEngine
from aurex.execution.kill_switch import GlobalKillSwitch
from aurex.health import SystemHealthMonitor
from aurex.infrastructure.broker import MT5BrokerAdapter, OfficialMT5Gateway
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.market import MarketCache, MarketDataEngine
from aurex.observability import MetricsRegistry
from aurex.orchestration import StrategyOrchestrationEngine, StrategyRegistry
from aurex.recovery import RecoveryEngine
from aurex.recovery.reconciliation_barrier import ReconciliationBarrier
from aurex.risk import InstitutionalRiskEngine
from aurex.scheduler import RuntimeScheduler
from aurex.structure import MarketStructureEngine


@dataclass(frozen=True)
class RuntimeDependencies:
    """Factories keep runtime infrastructure replaceable in production and tests."""

    gateway_factory: Callable[[], object] = OfficialMT5Gateway
    pipeline_factory: Callable[[object], object] | None = None
    strategy_performance_service: object | None = None
    paper_outcome_publisher: object | None = None
    strategy_performance_storage: object | None = None
    subscription_guard: object | None = None
    notification_subscriber: object | None = None
    runtime_profile: object | None = None
    notification_factory: Callable[[object], object] | None = None
    secret_provider: object | None = None
    operator_service_factory: object | None = None


@dataclass
class RuntimeContainer:
    """Concrete services assembled at the runtime boundary."""

    configuration: object
    database: SQLiteDatabase
    knowledge: KnowledgeBaseRepository
    events: EventBus
    metrics: MetricsRegistry
    mt5_gateway: object
    broker: MT5BrokerAdapter
    market_cache: MarketCache
    market: MarketDataEngine
    structure: MarketStructureEngine
    ai: DeterministicAIDecisionEngine
    risk: InstitutionalRiskEngine
    execution: UniversalExecutionEngine
    strategies: StrategyRegistry
    orchestrator: StrategyOrchestrationEngine
    scheduler: RuntimeScheduler
    health: SystemHealthMonitor
    recovery: RecoveryEngine
    kill_switch: GlobalKillSwitch | None = None
    reconciliation_barrier: ReconciliationBarrier | None = None
    trading_pipeline: object | None = None
    operator_services: object | None = None
    runtime_symbol_readiness: tuple[object, ...] = ()
    runtime_ready_symbols: tuple[str, ...] = ()


class RuntimeBootstrap:
    """Constructs runtime dependencies through public AUREX interfaces only."""

    def __init__(self, root: Path, dependencies: RuntimeDependencies = RuntimeDependencies()) -> None:
        self._root = self._resolve_root(root)
        self._dependencies = dependencies

    async def compose_trading(self, profile, plugin_service, *services):
        """Compose profile-driven plugins/pipeline through injected public services."""
        from aurex.runtime.bootstrap_composition import RuntimeBootstrapComposer
        container = self.build()
        return await RuntimeBootstrapComposer(container.events).compose(profile, plugin_service, *services, container.scheduler)

    async def compose_profile_runtime(self, profile_store, profile_composer, services):
        """Load a validated stored profile and compose only its injected public services."""
        profile = profile_store.load()
        container = self.build()
        pipeline, report = await profile_composer.compose(profile, services)
        container.trading_pipeline = pipeline
        return container, profile, report

    def build(self) -> RuntimeContainer:
        """Build the runtime graph without connecting to a broker or running jobs."""
        configuration = ConfigurationManager(self._root / "config").load_base()
        database = SQLiteDatabase(self._root / "data" / "database" / "aurex.db")
        database.migrate()
        knowledge = KnowledgeBaseRepository(database)
        events = EventBus()
        performance_service = self._dependencies.strategy_performance_service
        if performance_service is None and self._dependencies.strategy_performance_storage is not None:
            from aurex.strategy_performance import (
                StrategyPerformanceRepository,
                StrategyPerformanceService,
            )
            performance_service = StrategyPerformanceService(StrategyPerformanceRepository(self._dependencies.strategy_performance_storage))
        from aurex.intelligence import DuplicateSubscriptionGuard
        guard = self._dependencies.subscription_guard or DuplicateSubscriptionGuard()
        if performance_service is not None:
            from aurex.strategy_performance import PaperPerformanceSubscriber
            subscriber = PaperPerformanceSubscriber(performance_service).handle
            if guard.register("paper.trade.closed", subscriber): events.subscribe("paper.trade.closed", subscriber)
        if self._dependencies.paper_outcome_publisher is not None:
            subscriber = self._dependencies.paper_outcome_publisher.handle
            if guard.register("paper.trade.terminal", subscriber): events.subscribe("paper.trade.terminal", subscriber)
        notification = self._dependencies.notification_subscriber
        if notification is None and self._dependencies.runtime_profile is not None and self._dependencies.notification_factory is not None:
            configuration = self._dependencies.runtime_profile.notification_configuration
            if configuration.enabled:
                try:
                    notification = self._dependencies.notification_factory(configuration, self._dependencies.secret_provider)
                except TypeError:
                    notification = self._dependencies.notification_factory(configuration)
        if notification is not None and notification.enabled:
            for event_name in ("runtime.pipeline.started", "runtime.pipeline.finished", "runtime.pipeline.failed", "runtime.pipeline.coordinator_complete", "runtime.pipeline.news_complete", "runtime.pipeline.adaptive_complete", "runtime.pipeline.ai_complete", "runtime.pipeline.risk_complete", "runtime.pipeline.execution_complete", "execution.completed", "execution.failed", "plugin.loaded", "plugin.rejected", "strategy.performance.updated", "paper.trade.terminal", "paper.trade.closed"):
                if guard.register(event_name, notification.handle): events.subscribe(event_name, notification.handle)
        metrics = MetricsRegistry()
        mt5_gateway = self._dependencies.gateway_factory()
        broker = MT5BrokerAdapter(mt5_gateway, events, knowledge, metrics)
        market_cache = MarketCache()
        market = MarketDataEngine(market_cache, events, knowledge, metrics)
        structure = MarketStructureEngine(events, knowledge, metrics)
        ai = DeterministicAIDecisionEngine(events, knowledge, metrics)
        risk = InstitutionalRiskEngine(events, knowledge, metrics)
        execution = UniversalExecutionEngine(broker, events, knowledge, metrics)
        kill_switch = GlobalKillSwitch(knowledge, "")
        barrier = ReconciliationBarrier()
        execution.configure_kill_switch(kill_switch)
        execution.configure_reconciliation_barrier(barrier)
        strategies = StrategyRegistry()
        # The application composition caller supplies account/profile context and strategy plugins.
        # An empty registry is intentionally safe: orchestration performs no trade work.
        orchestrator = StrategyOrchestrationEngine(strategies, ai, risk, execution, events, knowledge, metrics)
        scheduler = RuntimeScheduler(events, knowledge, metrics)
        health = SystemHealthMonitor((), events, knowledge, metrics)
        recovery = RecoveryEngine({}, events, knowledge, metrics)
        container = RuntimeContainer(configuration, database, knowledge, events, metrics, mt5_gateway, broker, market_cache, market, structure, ai, risk,
                                     execution, strategies, orchestrator, scheduler, health, recovery,
                                     kill_switch=kill_switch, reconciliation_barrier=barrier)
        if self._dependencies.pipeline_factory:
            container.trading_pipeline = self._dependencies.pipeline_factory(container)
        if self._dependencies.operator_service_factory:
            container.operator_services = self._dependencies.operator_service_factory.build()
        return container

    @staticmethod
    def _resolve_root(root: Path) -> Path:
        """Use the supplied project root, with a Windows-friendly fallback for portable tests."""
        if (root / "config" / "base.json").exists():
            return root
        current = Path.cwd()
        if (current / "config" / "base.json").exists():
            return current
        return root

