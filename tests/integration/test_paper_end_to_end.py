import asyncio
from datetime import UTC,datetime
from decimal import Decimal
from types import SimpleNamespace
from aurex.ai_adaptive import AdaptiveEngine,AdaptiveHistory,AdaptiveConfiguration
from aurex.core.contracts.strategy import TradeProposal
from aurex.core.events import DomainEvent
from aurex.intelligence import EventBus
from aurex.news_filter import InMemoryNewsCalendarProvider,NewsFilter,NewsFilterConfiguration
from aurex.paper_validation import PaperTrade,TradeLifecycleTracker
from aurex.strategy_coordinator import StrategyCoordinator
from aurex.strategy_performance import PaperPerformanceSubscriber,StrategyPerformanceRepository,StrategyPerformanceService,TradeOutcome
from aurex.runtime.trading_pipeline import RuntimeTradingPipeline
class Plugin:
 strategy_id='strategy'
 async def evaluate(self,c):return [TradeProposal(strategy_id='strategy',symbol='XAUUSDC',direction='BUY',rationale='x',confidence_hint=.8,entry_price=100,stop_loss=99,take_profit=102,timeframe='M1')]
class Plugins:
 def enabled(self):return (SimpleNamespace(plugin=Plugin()),)
class AI:
 async def evaluate(self,p,c):return SimpleNamespace(accepted=True)
class Risk:
 async def evaluate(self,*x):return SimpleNamespace(approved=True)
class Exec:
 async def execute(self,x):return SimpleNamespace(status='open')
def test_public_paper_pipeline_terminal_outcome_updates_history():
 async def run():
  events=EventBus();repo=StrategyPerformanceRepository();service=StrategyPerformanceService(repo);events.subscribe('paper.trade.closed',PaperPerformanceSubscriber(service).handle)
  pipe=RuntimeTradingPipeline(Plugins(),StrategyCoordinator(),NewsFilter(InMemoryNewsCalendarProvider(),NewsFilterConfiguration()),AdaptiveEngine(AdaptiveHistory(),AdaptiveConfiguration(minimum_confidence=.1)),AI(),Risk(),Exec(),lambda *x:asyncio.sleep(0,result={'correlation_id':'c'}),lambda *x:('r','a','p'),lambda *x:'e',events)
  result=await pipe.run();assert len(result.executions)==1
  now=datetime.now(UTC);out=TradeOutcome(trade=PaperTrade(trade_id='t',symbol='XAUUSDC',strategy_id='strategy',opened_at=now,closed_at=now,entry=Decimal('100'),exit=Decimal('102'),volume=Decimal('1'),profit=Decimal('2'),rr=Decimal('2'),outcome='take_profit'),execution_mode='paper',timeframe='M1');await events.publish(DomainEvent(event_id='terminal',event_type='paper.trade.closed',occurred_at=now,correlation_id='c',payload={'outcome':out.model_dump(mode='json')}));assert service.historical_snapshot().performances[0].winning_trades==1
 asyncio.run(run())
