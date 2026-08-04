import asyncio
from datetime import UTC,datetime
from decimal import Decimal
from aurex.core.events import DomainEvent
from aurex.execution import PaperOutcomePublisher
from aurex.paper_validation import PaperTrade,TradeLifecycleTracker
class A:
 def __init__(self):self.calls=[]
 async def publish_terminal_outcome(self,outcome,c):self.calls.append((outcome,c))
def test_terminal_paper_outcome_publishes_once():
 async def run():
  t=TradeLifecycleTracker();now=datetime.now(UTC);t.open(PaperTrade(trade_id='x',symbol='X',strategy_id='s',opened_at=now,entry=Decimal('1'),volume=Decimal('1')));t.close('x',Decimal('2'),Decimal('1'),Decimal('2'),'take_profit',now);a=A();p=PaperOutcomePublisher(t,a);e=DomainEvent(event_id='e',event_type='paper.trade.terminal',occurred_at=now,correlation_id='c',payload={'trade_id':'x'});await p.handle(e);await p.handle(e);assert len(a.calls)==1 and a.calls[0][0].trade.outcome=='take_profit'
 asyncio.run(run())
