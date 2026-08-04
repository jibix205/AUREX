import asyncio
from datetime import UTC,datetime
from decimal import Decimal
from aurex.intelligence import EventBus
from aurex.paper_validation import PaperTrade,TradeLifecycleTracker

def test_all_terminal_outcomes_publish_deterministic_terminal_events():
 async def run():
  events=EventBus();seen=[]
  async def capture(e):seen.append(e)
  events.subscribe('paper.trade.terminal',capture);tracker=TradeLifecycleTracker(events);now=datetime.now(UTC)
  for index,outcome in enumerate(('take_profit','stop_loss','breakeven','trailing_stop','manual_close','partial_close')):
   trade_id=str(index);tracker.open(PaperTrade(trade_id=trade_id,symbol='X',strategy_id='s',opened_at=now,entry=Decimal('1'),volume=Decimal('1')));closed=await tracker.terminal(trade_id,Decimal('1'),Decimal('0'),Decimal('0'),outcome,now,'c');assert closed.outcome==outcome and closed.closed_at==now
  assert [e.payload['outcome'] for e in seen]==['take_profit','stop_loss','breakeven','trailing_stop','manual_close','partial_close'] and all(e.correlation_id=='c' for e in seen)
 asyncio.run(run())
