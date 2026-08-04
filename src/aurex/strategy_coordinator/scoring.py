from decimal import Decimal
class ProposalScorer:
 def __init__(self,priorities=None):self.priorities=priorities or {}
 def score(self,p):
  meta=p.metadata;confidence=float(meta.get('confidence_score',p.confidence_hint*100));rr=float(meta.get('risk_reward',0));spread=float(meta.get('spread',0));atr=float(meta.get('atr',0));priority=self.priorities.get(p.strategy_id,100)
  factors={'confidence':min(100,confidence)*.55,'reward_risk':min(3,rr)/3*20,'atr':10 if atr>0 else 0,'spread':10 if spread>=0 else 0,'priority':max(0,10-priority/10)}
  return min(100,sum(factors.values())),factors
