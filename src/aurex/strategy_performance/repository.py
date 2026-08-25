from aurex.strategy_performance.statistics import compute


class StrategyPerformanceRepository:
 def __init__(self,storage=None,metrics=None,events=None):self._storage,self.metrics,self.events=storage,metrics,events;self._records=list(storage.load_trade_outcomes()) if storage else []
 def record_trade(self,outcome):
  if any(x.trade.trade_id==outcome.trade.trade_id for x in self._records):return
  self._records.append(outcome)
  if self._storage:self._storage.append_trade_outcome(outcome)
  self.metrics and self.metrics.increment('strategy_performance_updates')
 def strategy_history(self,strategy_id):return tuple(x for x in self._records if x.trade.strategy_id==strategy_id)
 def strategy_snapshot(self,strategy_id):return compute(self.strategy_history(strategy_id))
 def symbol_snapshot(self,symbol):return compute([x for x in self._records if x.trade.symbol==symbol])
 def overall_snapshot(self):return compute(self._records)
 def top_strategies(self):return tuple(sorted({x.trade.strategy_id for x in self._records},key=lambda s:self.strategy_snapshot(s).profitability_score,reverse=True))
 def bottom_strategies(self):return tuple(reversed(self.top_strategies()))
