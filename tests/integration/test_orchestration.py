import asyncio
from datetime import UTC,datetime
from decimal import Decimal
from pathlib import Path
from aurex.core.contracts.ai_decision import DecisionScores,Recommendation
from aurex.core.contracts.strategy import StrategyContext,TradeProposal
from aurex.core.enums import AssetClass
from aurex.execution import ExecutionResult,ExecutionStatus
from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.infrastructure.database import KnowledgeBaseRepository,SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.market.models import MarketActivity,MarketHealth,MarketIntelligenceSnapshot
from aurex.observability import MetricsRegistry
from aurex.orchestration import OrchestrationContext,StrategyOrchestrationEngine,StrategyRegistry
from aurex.risk import AccountRiskSnapshot,RiskDecision,RiskPolicy
class S:
 priority=1
 @property
 def strategy_id(self):return 's'
 async def initialize(self,c):pass
 async def shutdown(self):pass
 async def evaluate(self,c):return [TradeProposal(strategy_id='s',symbol='EURUSD',direction='BUY',rationale='x',confidence_hint=.5,timeframe='M5',entry_price=1.2,stop_loss=1.19,take_profit=1.22)]
class AI:
 async def evaluate(self,*a,**k):return DecisionScores(trade_confidence=.8,entry_quality=.8,exit_quality=.8,structure_quality=.8,liquidity_quality=.8,market_health_score=.8,session_score=.8,spread_score=.8,volatility_score=.8,risk_suitability_score=.8,risk_score=.2,probability_score=.8,recommendation=Recommendation.ACCEPT,accepted=True,explanation='ok')
class Risk:
 async def evaluate(self,*a,**k):return RiskDecision(decision_id='r',timestamp=datetime.now(UTC),approved=True,approved_risk_percent=Decimal('1'),approved_lot_size=Decimal('.1'),validated_stop_loss=Decimal('1.19'),validated_take_profit=Decimal('1.22'),explanation='ok')
class Exec:
 async def execute(self,r):return ExecutionResult(execution_id='e',status=ExecutionStatus.OPEN,timestamp=datetime.now(UTC),latency_ms=0,explanation='ok')
def test_routes_full_pipeline_and_rejects_duplicate(tmp_path:Path):
 async def run():
  db=SQLiteDatabase(tmp_path/'o.db');db.migrate();repo=KnowledgeBaseRepository(db);bus=EventBus();events=[]
  async def cap(e):events.append(str(e.event_type))
  bus.subscribe('*',cap);reg=StrategyRegistry();reg.register(S());now=datetime.now(UTC)
  ctx=OrchestrationContext(strategy_context=StrategyContext(evaluation_time=now,profile_name='demo',enabled_symbols=['EURUSD']),account=AccountRiskSnapshot(account_id='a',balance=Decimal('10000'),equity=Decimal('10000'),free_margin=Decimal('9000'),used_margin=Decimal('0'),daily_risk_used_percent=Decimal('0'),weekly_loss_percent=Decimal('0'),monthly_loss_percent=Decimal('0'),peak_equity=Decimal('10000'),floating_drawdown_percent=Decimal('0')),policy=RiskPolicy(),market=MarketIntelligenceSnapshot(symbol='EURUSD',observed_at=now,asset_class=AssetClass.FOREX,market_available=True,session_open=True,continuous_market=False,health=MarketHealth.HEALTHY,activity=MarketActivity.ACTIVE),symbol=SymbolCapabilities(canonical_symbol='EURUSD',broker_symbol='EURUSD',asset_class=AssetClass.FOREX),max_acceptable_spread=.01)
  engine=StrategyOrchestrationEngine(reg,AI(),Risk(),Exec(),bus,repo,MetricsRegistry());assert await engine.run(ctx)==['execution_completed'];assert await engine.run(ctx)==[];assert 'strategy.pipeline_completed' in events
 asyncio.run(run())
