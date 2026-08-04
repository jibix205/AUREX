import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from aurex.ai import DeterministicAIDecisionEngine
from aurex.ai_adaptive import AdaptiveConfiguration, AdaptiveEngine, AdaptiveHistory
from aurex.core.contracts.ai_decision import DecisionScores, Recommendation
from aurex.core.contracts.strategy import StrategyContext, TradeProposal
from aurex.core.enums import AssetClass
from aurex.execution import ExecutionRequest, OrderType
from aurex.health import SystemHealthMonitor
from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.market.models import MarketActivity, MarketHealth, MarketIntelligenceSnapshot, Timeframe
from aurex.news_filter import NewsFilter, NewsFilterConfiguration
from aurex.observability import MetricsRegistry, RuntimeMetrics
from aurex.paper_validation import PaperTrade
from aurex.plugins import PluginCompatibilityChecker, PluginManifest, PluginRegistry
from aurex.recovery import RecoveryEngine
from aurex.risk import AccountRiskSnapshot, InstitutionalRiskEngine, RiskPolicy, RiskRequest
from aurex.runtime.paper_runtime import PaperRuntimeServices, PaperTradingRuntimeComposer
from aurex.runtime.plugins import PluginDiscoveryService, RuntimeStrategyConfiguration
from aurex.runtime.trading_pipeline import RuntimeTradingPipeline
from aurex.scheduler import RuntimeScheduler
from aurex.strategy_coordinator import StrategyCoordinator
from aurex.orchestration import StrategyRegistry


class AcceptanceBroker:
    def __init__(self) -> None:
        self.place_order_calls = 0

    @property
    def is_connected(self) -> bool:
        return True

    async def place_order(self, request) -> dict[str, object]:
        self.place_order_calls += 1
        return {"accepted": False, "message": "paper mode must not call broker placement"}

    async def modify_position(self, *args) -> dict[str, object]:
        return {"accepted": True}

    async def close_position(self, *args) -> dict[str, object]:
        return {"accepted": True}

    async def cancel_order(self, *args) -> dict[str, object]:
        return {"accepted": True}

    async def positions(self, *args) -> list[dict[str, object]]:
        return []

    async def orders(self, *args) -> list[dict[str, object]]:
        return []


class StrategyPlugin:
    def __init__(self, strategy_id: str, symbol: str, confidence: float = 0.8, priority: int = 100):
        self.manifest = PluginManifest(
            plugin_id=strategy_id,
            name=strategy_id,
            version="1.0.0",
            supported_symbols=(symbol,),
            supported_timeframes=("M5",),
            supported_execution_modes=("paper",),
        )
        self.strategy_id = strategy_id
        self.symbol = symbol
        self.priority = priority
        self.confidence = confidence

    async def initialize(self, configuration: dict[str, object]) -> None:
        return None

    async def evaluate(self, context: StrategyContext) -> list[TradeProposal]:
        return [
            TradeProposal(
                strategy_id=self.strategy_id,
                symbol=self.symbol,
                direction="BUY",
                rationale="deterministic acceptance fixture proposal",
                confidence_hint=self.confidence,
                timeframe="M5",
                entry_price=1.2,
                stop_loss=1.19,
                take_profit=1.22,
            )
        ]

    async def shutdown(self) -> None:
        return None


class StaticPluginLoader:
    def __init__(self, plugins: tuple[StrategyPlugin, ...]):
        self.plugins = plugins

    def discover(self) -> tuple[StrategyPlugin, ...]:
        return tuple(sorted(self.plugins, key=lambda plugin: (plugin.priority, plugin.strategy_id)))


class EmptyNewsProvider:
    def events(self) -> tuple:
        return ()


class RejectingAI:
    async def evaluate(self, proposal, context):
        return DecisionScores(
            trade_confidence=0.1,
            entry_quality=0.1,
            exit_quality=0.1,
            structure_quality=0.1,
            liquidity_quality=0.1,
            market_health_score=0.1,
            session_score=0.1,
            spread_score=0.1,
            volatility_score=0.1,
            risk_suitability_score=0.1,
            risk_score=0.9,
            probability_score=0.1,
            recommendation=Recommendation.REJECT,
            accepted=False,
            explanation="deterministic rejection",
        )


@dataclass
class RuntimeCompositionFixture:
    tmp_path: Path
    symbol_name: str = "XAUUSDC"

    def __post_init__(self) -> None:
        self.tmp_path.mkdir(parents=True, exist_ok=True)
        self.database = SQLiteDatabase(self.tmp_path / "runtime.db")
        self.database.migrate()
        self.knowledge = KnowledgeBaseRepository(self.database)
        self.events = EventBus()
        self.event_log: list[str] = []
        self.metrics = MetricsRegistry()
        self.runtime_metrics = RuntimeMetrics(self.metrics)
        self.broker = AcceptanceBroker()
        self.scheduler = RuntimeScheduler(self.events, self.knowledge, self.metrics)
        self.health = SystemHealthMonitor((), self.events, self.knowledge, self.metrics)
        self.recovery = RecoveryEngine({}, self.events, self.knowledge, self.metrics)
        self.events.subscribe("*", self._capture)
        self.paper = PaperTradingRuntimeComposer(
            self.events,
            self.broker,
            self.knowledge,
            self.metrics,
        ).compose(storage_path=self.tmp_path / "strategy_performance.jsonl")

    async def _capture(self, event) -> None:
        self.event_log.append(str(event.event_type))

    def plugins(self, *strategy_ids: str) -> tuple[StrategyPlugin, ...]:
        return tuple(
            StrategyPlugin(strategy_id, self.symbol_name, confidence=0.8, priority=index)
            for index, strategy_id in enumerate(strategy_ids)
        )

    async def discover_plugins(self, plugins: tuple[StrategyPlugin, ...], enabled: tuple[str, ...]):
        plugin_registry = PluginRegistry(PluginCompatibilityChecker())
        strategy_registry = StrategyRegistry()
        service = PluginDiscoveryService(
            StaticPluginLoader(plugins),
            plugin_registry,
            strategy_registry,
            self.events,
            self.metrics,
        )
        report = await service.load(RuntimeStrategyConfiguration(enabled_strategies=enabled))
        return SimpleNamespace(service=service, plugins=plugin_registry, strategies=strategy_registry, report=report)

    async def pipeline(
        self,
        plugins: tuple[StrategyPlugin, ...] | None = None,
        enabled: tuple[str, ...] | None = None,
        ai: object | None = None,
        policy: RiskPolicy | None = None,
    ) -> RuntimeTradingPipeline:
        selected = plugins or self.plugins("strategy-a")
        discovery = await self.discover_plugins(selected, enabled or tuple(p.strategy_id for p in selected))
        return RuntimeTradingPipeline(
            discovery.plugins,
            StrategyCoordinator(),
            NewsFilter(EmptyNewsProvider(), NewsFilterConfiguration()),
            AdaptiveEngine(AdaptiveHistory(), AdaptiveConfiguration(minimum_confidence=0.1), self.paper.performance_service, self.metrics),
            ai or DeterministicAIDecisionEngine(self.events, self.knowledge, self.metrics),
            InstitutionalRiskEngine(self.events, self.knowledge, self.metrics),
            self.paper.execution,
            self.context,
            lambda proposal, decision, context: (
                self.risk_request(proposal, decision, context),
                self.account(),
                policy or RiskPolicy(),
            ),
            self.execution_request,
            self.events,
            self.metrics,
        )

    async def context(self, plugin=None, proposal=None) -> dict[str, object] | StrategyContext:
        if proposal is None:
            return StrategyContext(
                evaluation_time=datetime.now(UTC),
                profile_name="acceptance",
                enabled_symbols=[self.symbol_name],
            )
        return {
            "correlation_id": "acceptance-correlation",
            "account_id": "demo",
            "timeframe": Timeframe.M5,
            "market": self.market(proposal.symbol),
            "symbol": self.symbol(proposal.symbol),
            "spread": Decimal("0.0001"),
            "max_acceptable_spread": Decimal("0.0010"),
            "schedule_allowed": True,
            "news_allowed": True,
        }

    def market(self, symbol: str) -> MarketIntelligenceSnapshot:
        return MarketIntelligenceSnapshot(
            symbol=symbol,
            observed_at=datetime.now(UTC),
            asset_class="metal" if symbol == "XAUUSDC" else "crypto",
            market_available=True,
            session_open=True,
            continuous_market=symbol == "BTCUSDC",
            health=MarketHealth.HEALTHY,
            activity=MarketActivity.ACTIVE,
        )

    def symbol(self, symbol: str) -> SymbolCapabilities:
        return SymbolCapabilities(
            canonical_symbol=symbol,
            broker_symbol=symbol,
            asset_class=AssetClass.METAL if symbol == "XAUUSDC" else AssetClass.CRYPTO,
            tick_size=Decimal("0.01"),
            tick_value=Decimal("1"),
            digits=2,
            point=Decimal("0.01"),
            min_volume=Decimal("0.01"),
            max_volume=Decimal("100"),
            volume_step=Decimal("0.01"),
            trading_allowed=True,
        )

    def account(self) -> AccountRiskSnapshot:
        return AccountRiskSnapshot(
            account_id="demo",
            balance=Decimal("10000"),
            equity=Decimal("10000"),
            free_margin=Decimal("9000"),
            used_margin=Decimal("0"),
            daily_risk_used_percent=Decimal("0"),
            weekly_loss_percent=Decimal("0"),
            monthly_loss_percent=Decimal("0"),
            peak_equity=Decimal("10000"),
            floating_drawdown_percent=Decimal("0"),
        )

    def risk_request(self, proposal, decision, context) -> RiskRequest:
        return RiskRequest(
            proposal=proposal,
            timeframe=Timeframe.M5,
            entry_price=Decimal(str(proposal.entry_price or "1.2")),
            stop_loss=Decimal(str(proposal.stop_loss or "1.19")),
            take_profit=Decimal(str(proposal.take_profit or "1.22")),
            ai_decision=decision,
            symbol=context["symbol"],
            market=context["market"],
            spread=Decimal(str(context["spread"])),
        )

    def execution_request(self, proposal, decision, risk_decision, context) -> ExecutionRequest:
        return ExecutionRequest(
            request_id=f"exec-{proposal.strategy_id}",
            account_id="demo",
            proposal=proposal,
            ai_decision=decision,
            risk_decision=risk_decision,
            symbol=context["symbol"],
            market=context["market"],
            order_type=OrderType.BUY,
            requested_price=Decimal(str(proposal.entry_price or "1.2")),
            correlation_id=str(context["correlation_id"]),
        )

    async def close_paper_trade(self, services: PaperRuntimeServices, outcome: str) -> None:
        now = datetime.now(UTC)
        services.tracker.open(
            PaperTrade(
                trade_id=outcome,
                symbol=self.symbol_name,
                strategy_id="strategy-a",
                opened_at=now,
                entry=Decimal("1.2"),
                volume=Decimal("0.10"),
            )
        )
        await services.tracker.terminal(
            outcome,
            Decimal("1.3"),
            Decimal("1"),
            Decimal("1"),
            outcome,
            now,
            "acceptance-correlation",
        )
