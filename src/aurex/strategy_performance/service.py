from datetime import UTC,datetime
from aurex.ai_adaptive.models import HistoricalStrategySnapshot
class StrategyPerformanceService:
 def __init__(self,repository):self.repository=repository
 def historical_snapshot(self):return HistoricalStrategySnapshot(performances=tuple(self.repository.strategy_snapshot(s) for s in self.repository.top_strategies()))
