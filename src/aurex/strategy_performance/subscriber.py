"""Replay-safe EventBus subscriber for immutable completed paper trade outcomes."""
from aurex.strategy_performance.models import TradeOutcome


class PaperPerformanceSubscriber:
 def __init__(self,service=None,metrics=None,events=None):self.service,self.metrics,self.events=service,metrics,events;self._seen=set()
 async def handle(self,event):
  if self.service is None or event.event_type!='paper.trade.closed' or event.event_id in self._seen:return
  outcome=TradeOutcome.model_validate(event.payload['outcome'])
  if outcome.trade.closed_at is None:return
  self._seen.add(event.event_id)
  self.service.repository.record_trade(outcome)
  self.metrics and self.metrics.increment('strategy_performance_updates')
  if self.events:
   from datetime import UTC, datetime

   from aurex.core.events import DomainEvent, EventType
   from aurex.core.utilities.identifiers import new_correlation_id
   await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=EventType.STRATEGY_PERFORMANCE_UPDATED,occurred_at=datetime.now(UTC),correlation_id=event.correlation_id,payload={'strategy_id':outcome.trade.strategy_id,'trade_id':outcome.trade.trade_id}))
