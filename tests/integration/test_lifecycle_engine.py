import asyncio
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from aurex.execution import ExecutionResult, ExecutionStatus, PositionSnapshot
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.lifecycle import LifecyclePolicy, LifecycleRequest, TradeLifecycleEngine
from aurex.market.models import MarketActivity, MarketHealth, MarketIntelligenceSnapshot
from aurex.observability import MetricsRegistry


class FakeExecution:
 async def modify(self,*args):return ExecutionResult(execution_id='m',status=ExecutionStatus.OPEN,timestamp=datetime.now(UTC),position_id='p',latency_ms=0,explanation='ok')
 async def close(self,*args):return ExecutionResult(execution_id='c',status=ExecutionStatus.PARTIAL,timestamp=datetime.now(UTC),position_id='p',latency_ms=0,explanation='ok')
def test_lifecycle_modifies_and_persists_events(tmp_path:Path):
 async def run():
  db=SQLiteDatabase(tmp_path/'l.db');db.migrate();events=[]
  async def cap(e):events.append(str(e.event_type))
  bus=EventBus();bus.subscribe('*',cap);now=datetime.now(UTC)
  p=PositionSnapshot(position_id='p',account_id='a',symbol='EURUSD',strategy_id='s',direction='BUY',volume=Decimal(1),entry_price=Decimal('1.1'),stop_loss=Decimal(1),status=ExecutionStatus.OPEN,opened_at=now,updated_at=now)
  market=MarketIntelligenceSnapshot(symbol='EURUSD',observed_at=now,asset_class='forex',market_available=True,session_open=True,continuous_market=False,health=MarketHealth.HEALTHY,activity=MarketActivity.ACTIVE)
  req=LifecycleRequest(position=p,current_price=Decimal('1.2'),market=market,policy=LifecyclePolicy(break_even_trigger=Decimal('.01'),break_even_lock_in=Decimal('.001'),partial_percentages=(Decimal(50),)),correlation_id='c')
  engine=TradeLifecycleEngine(FakeExecution(),bus,KnowledgeBaseRepository(db),MetricsRegistry())
  assert (await engine.apply_break_even(req)).success
  assert (await engine.partial_close(req,Decimal(50))).success
  assert not (await engine.partial_close(req,Decimal(50))).success
  assert 'position.break_even' in events and 'position.partial_closed' in events
  with db.connection() as connection:
   assert connection.execute("SELECT COUNT(*) AS count FROM knowledge_records WHERE category='position_lifecycle'").fetchone()['count'] >= 2
 asyncio.run(run())
