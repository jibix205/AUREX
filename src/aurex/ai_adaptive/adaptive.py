from aurex.ai_adaptive.models import *
from aurex.ai_adaptive.scoring import AdaptiveScorer


class AdaptiveEngine:
 def __init__(self,history,configuration=AdaptiveConfiguration(),performance_service=None,metrics=None):self.scorer=AdaptiveScorer(history,configuration);self.configuration=configuration;self.performance_service=performance_service;self.metrics=metrics
 def evaluate(self,proposals):
  if self.performance_service is not None:
   from aurex.ai_adaptive.history import AdaptiveHistory
   self.scorer.history=AdaptiveHistory(self.performance_service.historical_snapshot())
  scores=[];rejected=[]
  for p in proposals:
   base,adj,value,reasons=self.scorer.score(p);score=AdaptiveScore(proposal=p,base_confidence=base,adjustment=adj,score=value,reasoning=reasons);scores.append(score)
  ordered=sorted(scores,key=lambda x:(-x.score,x.proposal.strategy_id));accepted=[]
  for score in ordered:
   if score.score<self.configuration.minimum_confidence:rejected.append(AdaptiveDecision(score=score,accepted=False,reason='minimum_confidence'))
   elif len(accepted)>=self.configuration.maximum_simultaneous_accepted_proposals:rejected.append(AdaptiveDecision(score=score,accepted=False,reason='proposal_limit'))
   else:accepted.append(score.proposal)
  self.metrics and self.metrics.increment('adaptive_rejections',len(rejected))
  return AdaptiveResult(accepted_proposals=tuple(accepted),rejected_decisions=tuple(rejected),scores=tuple(ordered),winning_strategy_ranking=tuple(x.proposal.strategy_id for x in ordered))
