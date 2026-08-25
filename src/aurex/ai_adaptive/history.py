from aurex.ai_adaptive.models import HistoricalStrategySnapshot


class AdaptiveHistory:
 def __init__(self,snapshot=HistoricalStrategySnapshot()):self.snapshot=snapshot
 def performance(self,strategy_id):return next((x for x in self.snapshot.performances if x.strategy_id==strategy_id),None)
