import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from aurex.execution import ExecutionRequest, OrderType, UniversalExecutionEngine
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.market.models import MarketActivity, MarketHealth, MarketIntelligenceSnapshot
from aurex.observability import MetricsRegistry
from aurex.risk import InstitutionalRiskEngine, RiskPolicy
from tests.unit.risk.test_sizing import account, request


class FakeExecutionBroker:
    def __init__(self, accepted: bool=True): self.accepted=accepted; self._connected=True
    @property
    def is_connected(self)->bool:return self._connected
    async def place_order(self, request): return {"accepted":self.accepted,"order_id":"o1","position_id":"p1","fill_price":"1.2","filled_volume":"0.10","message":"fake"}
    async def modify_position(self,*args): return {"accepted":True}
    async def close_position(self,*args): return {"accepted":True}
    async def cancel_order(self,*args): return {"accepted":True}
    async def positions(self,*args): return []
    async def orders(self,*args): return []

def test_execution_market_pending_close_and_cancel_lifecycle(tmp_path:Path)->None:
 async def scenario()->None:
  db=SQLiteDatabase(tmp_path/'x.db');db.migrate(); repo=KnowledgeBaseRepository(db); bus=EventBus(); events=[]
  async def capture(e):events.append(str(e.event_type))
  bus.subscribe('*',capture)
  market=MarketIntelligenceSnapshot(symbol='EURUSD',observed_at=datetime.now(UTC),asset_class='forex',market_available=True,session_open=True,continuous_market=False,health=MarketHealth.HEALTHY,activity=MarketActivity.ACTIVE)
  rr=request().model_copy(update={'market':market, 'symbol': request().symbol.model_copy(update={'trading_allowed': True})})
  risk=await InstitutionalRiskEngine(bus,repo,MetricsRegistry()).evaluate(rr,account(),RiskPolicy())
  engine=UniversalExecutionEngine(FakeExecutionBroker(),bus,repo,MetricsRegistry())
  base=dict(request_id='r1',account_id='demo',proposal=rr.proposal,ai_decision=rr.ai_decision,risk_decision=risk,symbol=rr.symbol,market=market,correlation_id='c')
  opened=await engine.execute(ExecutionRequest(order_type=OrderType.BUY,**base)); assert opened.status=='open'
  closed=await engine.close('demo','p1','c');assert closed.status=='closed'
  pending=await engine.execute(ExecutionRequest(order_type=OrderType.BUY_LIMIT,requested_price=Decimal('1.1'),**{**base,'request_id':'r2'}));assert pending.status=='pending'
  cancelled=await engine.cancel('demo','o1','c');assert cancelled.status=='cancelled'
  assert 'execution.completed' in events and 'position.opened' in events and 'position.closed' in events and 'order.cancelled' in events
 asyncio.run(scenario())

def test_execution_refuses_invalid_ai_market_or_broker(tmp_path:Path)->None:
 async def scenario()->None:
  db=SQLiteDatabase(tmp_path/'x.db');db.migrate();repo=KnowledgeBaseRepository(db);market=MarketIntelligenceSnapshot(symbol='EURUSD',observed_at=datetime.now(UTC),asset_class='forex',market_available=False,session_open=False,continuous_market=False,health=MarketHealth.UNAVAILABLE,activity=MarketActivity.UNAVAILABLE)
  rr=request().model_copy(update={'market':market, 'symbol': request().symbol.model_copy(update={'trading_allowed': True})});risk=await InstitutionalRiskEngine(EventBus(),repo,MetricsRegistry()).evaluate(rr,account(),RiskPolicy(require_healthy_market=False,require_open_session=False))
  out=await UniversalExecutionEngine(FakeExecutionBroker(),EventBus(),repo,MetricsRegistry()).execute(ExecutionRequest(request_id='bad',account_id='demo',proposal=rr.proposal,ai_decision=rr.ai_decision,risk_decision=risk,symbol=rr.symbol,market=market,order_type=OrderType.BUY,correlation_id='c'))
  assert out.status=='rejected' and out.error.value=='market_unavailable'
 asyncio.run(scenario())

def test_execution_records_broker_rejection(tmp_path:Path)->None:
 async def scenario()->None:
  db=SQLiteDatabase(tmp_path/'reject.db');db.migrate();repo=KnowledgeBaseRepository(db)
  market=MarketIntelligenceSnapshot(symbol='EURUSD',observed_at=datetime.now(UTC),asset_class='forex',market_available=True,session_open=True,continuous_market=False,health=MarketHealth.HEALTHY,activity=MarketActivity.ACTIVE)
  rr=request().model_copy(update={'market':market, 'symbol': request().symbol.model_copy(update={'trading_allowed': True})}); risk=await InstitutionalRiskEngine(EventBus(),repo,MetricsRegistry()).evaluate(rr,account(),RiskPolicy())
  result=await UniversalExecutionEngine(FakeExecutionBroker(False),EventBus(),repo,MetricsRegistry()).execute(ExecutionRequest(request_id='r',account_id='demo',proposal=rr.proposal,ai_decision=rr.ai_decision,risk_decision=risk,symbol=rr.symbol,market=market,order_type=OrderType.BUY,correlation_id='c'))
  assert result.status=='rejected' and result.error.value=='broker_rejected'
 asyncio.run(scenario())
