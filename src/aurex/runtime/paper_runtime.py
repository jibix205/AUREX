"""Public composition for paper-trading runtime services."""
from dataclasses import dataclass
from pathlib import Path

from aurex.ai_adaptive import AdaptiveEngine, AdaptiveHistory
from aurex.execution import PaperExecutionAdapter, PaperOutcomePublisher, UniversalExecutionEngine
from aurex.intelligence import DuplicateSubscriptionGuard, EventBus
from aurex.notifications import NotificationSubscriber
from aurex.observability import MetricsRegistry
from aurex.paper_validation import TradeLifecycleTracker
from aurex.strategy_performance import (
    PaperPerformanceSubscriber,
    StrategyPerformanceRepository,
    StrategyPerformanceService,
)
from aurex.strategy_performance.storage import (
    JsonlStrategyPerformanceStorage,
    StrategyPerformanceStorage,
)


@dataclass(frozen=True)
class PaperRuntimeServices:
    """Composed public paper-trading services."""

    paper_adapter: PaperExecutionAdapter
    execution: UniversalExecutionEngine
    tracker: TradeLifecycleTracker
    outcome_publisher: PaperOutcomePublisher
    performance_storage: StrategyPerformanceStorage
    performance_repository: StrategyPerformanceRepository
    performance_service: StrategyPerformanceService
    performance_subscriber: PaperPerformanceSubscriber
    adaptive: AdaptiveEngine
    notification_subscriber: NotificationSubscriber | None
    metrics: object


class PaperTradingRuntimeComposer:
    """Wires paper execution, lifecycle outcomes, performance, adaptive refresh, and notifications."""

    def __init__(
        self,
        events: EventBus,
        broker: object,
        knowledge: object,
        metrics: object | None = None,
        subscription_guard: DuplicateSubscriptionGuard | None = None,
    ) -> None:
        self.events = events
        self.broker = broker
        self.knowledge = knowledge
        self.metrics = metrics or MetricsRegistry()
        self.subscription_guard = subscription_guard or DuplicateSubscriptionGuard()

    def compose(
        self,
        storage: StrategyPerformanceStorage | None = None,
        storage_path: Path | None = None,
        adaptive: AdaptiveEngine | None = None,
        notification_subscriber: NotificationSubscriber | None = None,
    ) -> PaperRuntimeServices:
        """Compose paper runtime services without calling broker order placement."""
        performance_storage = storage or JsonlStrategyPerformanceStorage(
            storage_path or Path("data") / "paper" / "strategy_performance.jsonl"
        )
        repository = StrategyPerformanceRepository(performance_storage, self.metrics, self.events)
        service = StrategyPerformanceService(repository)
        paper_adapter = PaperExecutionAdapter(self.events)
        execution = UniversalExecutionEngine(
            self.broker,
            self.events,
            self.knowledge,
            self.metrics,
            policy=paper_adapter,
        )
        tracker = TradeLifecycleTracker(self.events)
        outcome_publisher = PaperOutcomePublisher(tracker, paper_adapter, self.metrics)
        performance_subscriber = PaperPerformanceSubscriber(service, self.metrics, self.events)
        adaptive_engine = adaptive or AdaptiveEngine(AdaptiveHistory(), performance_service=service, metrics=self.metrics)
        adaptive_engine.performance_service = service

        self._subscribe("paper.trade.terminal", outcome_publisher.handle)
        self._subscribe("paper.trade.closed", performance_subscriber.handle)
        if notification_subscriber is not None:
            self._subscribe("paper.trade.terminal", notification_subscriber.handle)
            self._subscribe("paper.trade.closed", notification_subscriber.handle)

        return PaperRuntimeServices(
            paper_adapter=paper_adapter,
            execution=execution,
            tracker=tracker,
            outcome_publisher=outcome_publisher,
            performance_storage=performance_storage,
            performance_repository=repository,
            performance_service=service,
            performance_subscriber=performance_subscriber,
            adaptive=adaptive_engine,
            notification_subscriber=notification_subscriber,
            metrics=self.metrics,
        )

    def _subscribe(self, event_type: str, subscriber) -> None:
        if self.subscription_guard.register(event_type, subscriber):
            self.events.subscribe(event_type, subscriber)
