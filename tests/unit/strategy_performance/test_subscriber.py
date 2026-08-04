import asyncio
from datetime import UTC,datetime
from decimal import Decimal
from aurex.core.events import DomainEvent
from aurex.paper_validation import PaperTrade
from aurex.strategy_performance import *
def test_paper_subscriber_records_once_and_refreshes_snapshot():
 async def run():
  r=StrategyPerformanceRepository();s=StrategyPerformanceService(r);sub=PaperPerformanceSubscriber(s);now=datetime.now(UTC);o=TradeOutcome(trade=PaperTrade(trade_id='t',symbol='X',strategy_id='p',opened_at=now,closed_at=now,entry=Decimal('1'),exit=Decimal('2'),volume=Decimal('1'),profit=Decimal('2'),rr=Decimal('2'),outcome='take_profit'),execution_mode='paper',timeframe='M1');e=DomainEvent(event_id='e',event_type='paper.trade.closed',occurred_at=now,correlation_id='c',payload={'outcome':o.model_dump(mode='json')});await sub.handle(e);await sub.handle(e);assert s.historical_snapshot().performances[0].winning_trades==1
 asyncio.run(run())
