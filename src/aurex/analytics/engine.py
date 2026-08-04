from datetime import UTC,datetime
from decimal import Decimal
from time import perf_counter
from collections import defaultdict
from aurex.analytics.models import EquityCurveSnapshot,PerformanceSnapshot,TradeStatistics
from aurex.core.events import DomainEvent,EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry
class AnalyticsEngine:
 def __init__(self,knowledge:KnowledgeBaseRepository,events:EventBus,metrics:MetricsRegistry)->None:self.knowledge,self.events,self.metrics=knowledge,events,metrics
 async def snapshot(self,account_id:str)->PerformanceSnapshot:
  started=perf_counter();records=self.knowledge.list_knowledge('execution_history',account_id)+self.knowledge.list_knowledge('position_history',account_id)
  trades=[r.get('trade',r.get('result',r)) for r in records if isinstance(r,dict)]
  overall=self._stats(trades);group=lambda key:{k:self._stats([x for x in trades if str(x.get(key,'unknown'))==k]) for k in sorted({str(x.get(key,'unknown')) for x in trades})}
  curve=[];equity=Decimal('0');peak=Decimal('0')
  for t in trades:
   equity+=Decimal(str(t.get('profit',0)));peak=max(peak,equity);curve.append(EquityCurveSnapshot(timestamp=datetime.fromisoformat(t.get('timestamp',datetime.now(UTC).isoformat())),equity=equity,drawdown=peak-equity))
  now=datetime.now(UTC);out=PerformanceSnapshot(timestamp=now,account_id=account_id,statistics=overall,daily=group('day'),weekly=group('week'),monthly=group('month'),by_symbol=group('symbol'),by_strategy=group('strategy'),by_session=group('session'),equity_curve=tuple(curve))
  self.knowledge.upsert_knowledge('performance_snapshot',new_correlation_id(),out.model_dump(mode='json'),now,account_id);self.metrics.increment('analytics.snapshots');self.metrics.gauge('analytics.net_profit',float(overall.net_profit));self.metrics.gauge('analytics.win_rate',overall.win_rate);self.metrics.gauge('analytics.latency_ms',(perf_counter()-started)*1000)
  for kind in (EventType.ANALYTICS_SNAPSHOT_CREATED,EventType.ANALYTICS_UPDATED,EventType.PERFORMANCE_UPDATED):await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=kind,occurred_at=now,correlation_id=new_correlation_id(),account_id=account_id,payload={'net_profit':str(overall.net_profit),'trades':overall.total_trades}))
  return out
 @staticmethod
 def _stats(trades):
  profits=[Decimal(str(x.get('profit',0))) for x in trades];wins=[x for x in profits if x>0];losses=[x for x in profits if x<0];gross_profit=sum(wins,Decimal('0'));gross_loss=-sum(losses,Decimal('0'));net=sum(profits,Decimal('0'));equity=Decimal('0');peak=Decimal('0');maxdd=Decimal('0');cw=cl=bestw=bestl=0
  for p in profits:
   equity+=p;peak=max(peak,equity);maxdd=max(maxdd,peak-equity)
   if p>0:cw+=1;cl=0;bestw=max(bestw,cw)
   elif p<0:cl+=1;cw=0;bestl=max(bestl,cl)
  return TradeStatistics(total_trades=len(profits),wins=len(wins),losses=len(losses),win_rate=len(wins)/len(profits) if profits else 0,loss_rate=len(losses)/len(profits) if profits else 0,gross_profit=gross_profit,gross_loss=gross_loss,net_profit=net,profit_factor=float(gross_profit/gross_loss) if gross_loss else 0,expectancy=net/len(profits) if profits else Decimal('0'),average_rr=sum((float(x.get('rr',0)) for x in trades),0)/len(trades) if trades else 0,largest_win=max(wins,default=Decimal('0')),largest_loss=min(losses,default=Decimal('0')),consecutive_wins=bestw,consecutive_losses=bestl,maximum_drawdown=maxdd,current_drawdown=peak-equity)
