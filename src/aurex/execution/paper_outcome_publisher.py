"""Replay-safe bridge from paper lifecycle terminal events to immutable outcomes."""
from decimal import Decimal

from aurex.strategy_performance import TradeOutcome


class PaperOutcomePublisher:
 def __init__(self,tracker,paper_adapter,metrics=None):self.tracker,self.paper_adapter,self.metrics=tracker,paper_adapter,metrics;self._seen=set()
 async def handle(self,event):
  if event.event_type!='paper.trade.terminal' or event.event_id in self._seen:return
  payload=event.payload;trade_id=str(payload.get('trade_id',''));trade=next((x for x in self.tracker.trades() if x.trade_id==trade_id),None)
  if trade is None or trade.closed_at is None:return
  outcome=TradeOutcome(trade=trade,execution_mode='paper',timeframe=str(payload.get('timeframe','unknown')),confidence=float(payload.get('confidence',0)),spread=Decimal(str(payload.get('spread',0))),atr=Decimal(str(payload.get('atr',0))),session=str(payload.get('session','unknown')),execution_latency_ms=float(payload.get('execution_latency_ms',0)))
  self._seen.add(event.event_id)
  self.metrics and self.metrics.increment('paper_trade_closed')
  await self.paper_adapter.publish_terminal_outcome(outcome,event.correlation_id)
