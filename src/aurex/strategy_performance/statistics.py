from decimal import Decimal
from aurex.ai_adaptive.models import HistoricalStrategyPerformance
def compute(records):
 vals=[r.trade.profit or Decimal('0') for r in records];wins=[x for x in vals if x>0];loss=[x for x in vals if x<0];equity=peak=dd=Decimal('0');cw=cl=bw=bl=0
 for value in vals:
  equity+=value;peak=max(peak,equity);dd=max(dd,peak-equity)
  if value>0:cw+=1;cl=0;bw=max(bw,cw)
  elif value<0:cl+=1;cw=0;bl=max(bl,cl)
 total=len(records);return HistoricalStrategyPerformance(strategy_id=records[0].trade.strategy_id if records else 'unknown',total_proposals=total,accepted_proposals=total,rejected_proposals=0,winning_trades=len(wins),losing_trades=len(loss),win_rate=len(wins)/total if total else 0,average_reward_risk=float(sum((r.trade.rr or 0 for r in records),Decimal('0'))/total) if total else 0,average_holding_time=sum(((r.trade.closed_at-r.trade.opened_at).total_seconds() for r in records if r.trade.closed_at),0)/total if total else 0,average_confidence=sum(r.confidence for r in records)/total if total else 0,maximum_drawdown=float(dd),profitability_score=float(sum(vals,Decimal('0'))/total) if total else 0,winning_streak=bw,losing_streak=bl)
