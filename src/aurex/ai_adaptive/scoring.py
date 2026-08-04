class AdaptiveScorer:
 def __init__(self,history,configuration):self.history,self.configuration=history,configuration
 def score(self,proposal):
  base=proposal.confidence_hint;perf=self.history.performance(proposal.strategy_id);adjust=0;reasons=[]
  if perf and perf.total_proposals>=self.configuration.minimum_historical_sample_size:
   adjust+=(perf.profitability_score-.5)*self.configuration.maximum_confidence_adjustment*2
   adjust+=min(perf.winning_streak,5)*self.configuration.winning_streak_bonus
   adjust-=min(perf.losing_streak,5)*self.configuration.losing_streak_penalty
   reasons.append('historical_performance_applied')
  else:reasons.append('insufficient_historical_sample')
  adjust=max(-self.configuration.maximum_confidence_adjustment,min(self.configuration.maximum_confidence_adjustment,adjust));return base,adjust,max(0,min(1,base+adjust)),tuple(reasons)
