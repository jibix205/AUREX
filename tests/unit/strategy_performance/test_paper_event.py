import asyncio
from datetime import UTC,datetime
from decimal import Decimal
from aurex.intelligence import EventBus
from aurex.execution.policy import PaperExecutionAdapter
from aurex.paper_validation import PaperTrade
from aurex.strategy_performance import *
def test_paper_terminal_event_invokes_subscriber():
 async def run():
  events=EventBus();repo=StrategyPerformanceRepository();service=StrategyPerformanceService(repo);events.subscribe('paper.trade.closed',PaperPerformanceSubscriber(service).handle);adapter=PaperExecutionAdapter(events);now=datetime.now(UTC);out=TradeOutcome(trade=PaperTrade(trade_id='x',symbol='X',strategy_id='p',opened_at=now,closed_at=now,entry=Decimal('1'),exit=Decimal('2'),volume=Decimal('1'),profit=Decimal('1'),rr=Decimal('2'),outcome='take_profit'),execution_mode='paper',timeframe='M1');await adapter.publish_terminal_outcome(out,'c');assert service.historical_snapshot().performances[0].winning_trades==1
 asyncio.run(run())
