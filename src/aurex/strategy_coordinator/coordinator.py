from aurex.strategy_coordinator.models import *
from aurex.strategy_coordinator.scoring import ProposalScorer
from aurex.strategy_coordinator.filters import ProposalFilter
from aurex.strategy_coordinator.conflicts import resolve
class StrategyCoordinator:
 def __init__(self,priorities=None,max_per_symbol=2,proposal_filter=ProposalFilter(),metrics=None):self.scorer=ProposalScorer(priorities);self.max_per_symbol=max_per_symbol;self.filter=proposal_filter;self.metrics=metrics
 def coordinate(self,proposals):
  seen=set();valid=[];reject=[]
  for p in proposals:
   reason=self.filter.reason(p,seen)
   key=(p.strategy_id,p.symbol,p.direction,p.entry_price,p.stop_loss,p.take_profit)
   if reason:reject.append(CoordinatorDecision(proposal=p,accepted=False,reason=reason));continue
   seen.add(key);score,factors=self.scorer.score(p);valid.append(TradeProposalScore(proposal=p,score=score,factors=factors))
  accepted,rejected=resolve(valid,self.max_per_symbol);accepted=sorted(accepted,key=lambda x:(-x.score,x.proposal.strategy_id));reject.extend(CoordinatorDecision(proposal=x.proposal,accepted=False,reason='symbol_proposal_limit') for x in rejected)
  self.metrics and self.metrics.increment('coordinator_rejections',len(reject))
  items=tuple(x.proposal for x in accepted);return CoordinatorResult(accepted_proposals=items,rejected_decisions=tuple(reject),ranking=ProposalRanking(scores=tuple(sorted(valid,key=lambda x:-x.score))),winning_strategies=tuple(x.strategy_id for x in items),overall_confidence=sum(x.proposal.confidence_hint for x in accepted)/len(accepted) if accepted else 0)
