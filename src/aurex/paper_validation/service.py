from decimal import Decimal
from aurex.paper_validation.models import *
class TradeLifecycleTracker:
 def __init__(self,events=None):self._trades={};self.events=events
 def open(self,trade):self._trades[trade.trade_id]=trade
 def close(self,trade_id,exit_price,profit,rr,outcome,closed_at):
  t=self._trades[trade_id];closed=t.model_copy(update={'exit':exit_price,'profit':profit,'rr':rr,'outcome':outcome,'closed_at':closed_at});self._trades[trade_id]=closed
  return closed
 def trades(self):return tuple(self._trades.values())
 async def terminal(self,trade_id,exit_price,profit,rr,outcome,closed_at,correlation_id):
  closed=self.close(trade_id,exit_price,profit,rr,outcome,closed_at)
  if self.events:
   from aurex.core.events import DomainEvent
   from aurex.core.utilities.identifiers import new_correlation_id
   await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type='paper.trade.terminal',occurred_at=closed_at,correlation_id=correlation_id,payload={'trade_id':trade_id,'outcome':outcome}))
  return closed
class PaperTradingValidationService:
 def report(self,trades):
  def stats(items):
   vals=[x.profit or Decimal('0') for x in items];wins=[x for x in vals if x>0];loss=[x for x in vals if x<0];equity=peak=dd=Decimal('0');cw=cl=bw=bl=0
   for x in vals:
    equity+=x;peak=max(peak,equity);dd=max(dd,peak-equity)
    if x>0:cw+=1;cl=0;bw=max(bw,cw)
    elif x<0:cl+=1;cw=0;bl=max(bl,cl)
   return PaperTradingStatistics(trades=len(items),wins=len(wins),losses=len(loss),win_rate=len(wins)/len(items) if items else 0,loss_rate=len(loss)/len(items) if items else 0,profit_factor=float(sum(wins,Decimal('0'))/-sum(loss,Decimal('0'))) if loss else 0,average_rr=float(sum((x.rr or 0 for x in items),Decimal('0'))/len(items)) if items else 0,largest_winner=max(wins,default=Decimal('0')),largest_loser=min(loss,default=Decimal('0')),consecutive_wins=bw,consecutive_losses=bl,maximum_drawdown=dd,average_holding_seconds=sum(((x.closed_at-x.opened_at).total_seconds() for x in items if x.closed_at),0)/len(items) if items else 0)
  return PaperTradingReport(trades=tuple(trades),statistics=stats(trades),by_symbol={s:stats([x for x in trades if x.symbol==s]) for s in {x.symbol for x in trades}},by_strategy={s:stats([x for x in trades if x.strategy_id==s]) for s in {x.strategy_id for x in trades}})
class PipelineValidationRunner:
 def __init__(self,pipeline,tracker,service):self.pipeline,self.tracker,self.service=pipeline,tracker,service
 async def run(self):await self.pipeline.run();return self.service.report(self.tracker.trades())
