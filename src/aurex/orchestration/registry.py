"""Deterministic strategy registry; strategies remain isolated signal producers."""
from aurex.core.contracts.strategy import StrategyPlugin
class StrategyRegistry:
 def __init__(self)->None:self._items:dict[str,StrategyPlugin]={};self._enabled:dict[str,bool]={}
 def register(self,strategy:StrategyPlugin)->None:
  if not isinstance(strategy,StrategyPlugin):raise TypeError('Invalid strategy implementation.')
  if strategy.strategy_id in self._items:raise ValueError(f'Duplicate strategy ID: {strategy.strategy_id}')
  self._items[strategy.strategy_id]=strategy;self._enabled[strategy.strategy_id]=True
 def remove(self,strategy_id:str)->None:self._items.pop(strategy_id);self._enabled.pop(strategy_id)
 def enable(self,strategy_id:str)->None:self._enabled[strategy_…27104 tokens truncated… events, knowledge, metrics)
        structure = MarketStructureEngine(events, knowledge, metrics)
        ai = DeterministicAIDecisionEngine(events, knowledge, metrics)
        risk = InstitutionalRiskEngine(events, knowledge, metrics)
        execution = UniversalExecutionEngine(broker, events, knowledge, metrics)
        strategies = StrategyRegistry()
        # The application composition caller supplies account/profile context and strategy plugins.
        # An empty registry is intentionally safe: orchestration performs no trade work.
        orchestrator = StrategyOrchestrationEngine(strategies, ai, risk, execution, events, knowledge, metrics)
        scheduler = RuntimeScheduler(events, knowledge, metrics)
        health = SystemHealthMonitor((), events, knowledge, metrics)
        recovery = RecoveryEngine({}, events, knowledge, metrics)
        container = RuntimeContainer(configuration, database, knowledge, events, metrics, mt5_gateway, broker, market_cache, market, structure, ai, risk,
                                     execution, strategies, orchestrator, scheduler, health, recovery)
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
