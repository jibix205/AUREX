import asyncio
from datetime import UTC,datetime
from decimal import Decimal
from aurex.core.events import DomainEvent
from aurex.intelligence import EventBus
from aurex.paper_validation import PaperTrade
from aurex.strategy_performance import *
def test_performance_update_event_payload_is_immutable_and_identified():
 async def run():
  repo=StrategyPerformanceRepository();service=StrategyPerformanceService(repo);events=EventBus();seen=[]
  async def cap(e):seen.append(e)
  events.subscribe('strategy.performance.updated',cap);sub=PaperPerformanceSubscriber(service,events=events);now=datetime.now(UTC);o=TradeOutcome(trade=PaperTrade(trade_id='x',symbol='X',strategy_id='s',opened_at=now,closed_at=now,entry=Decimal('1'),exit=Decimal('2'),volume=Decimal('1'),profit=Decimal('1')),execution_mode='paper',timeframe='M1');await sub.handle(DomainEvent(event_id='e',event_type='paper.trade.closed',occurred_at=now,correlation_id='c',payload={'outcome':o.model_dump(mode='json')}));assert seen[0].payload['strategy_id']=='s' and seen[0].correlation_id=='c'
 asyncio.run(run())
