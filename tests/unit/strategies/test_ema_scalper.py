import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from aurex.core.contracts.strategy import StrategyContext
from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.market.models import (
 Candle,
 MarketActivity,
 MarketHealth,
 MarketIntelligenceSnapshot,
 Tick,
)
from aurex.strategies import EMAPullbackScalper, EMAPullbackScalperConfiguration
from aurex.structure.models import StructureState, TrendState


class D:
 def __init__(self):self.status=MarketIntelligenceSnapshot(symbol='XAUUSDC',observed_at=datetime.now(UTC),asset_class='metal',market_available=True,session_open=True,continuous_market=False,health=MarketHealth.HEALTHY,activity=MarketActivity.ACTIVE);self.caps=SymbolCapabilities(canonical_symbol='XAUUSDC',broker_symbol='XAUUSDC',asset_class='metal',point=Decimal('.01'),trading_allowed=True);self.tick=Tick(symbol='XAUUSDC',timestamp=datetime.now(UTC),bid=Decimal(300),ask=Decimal(301))
 def latest_tick(self,s):return self.tick
 def symbol_capabilities(self,s):return self.caps
 def market_status(self,s):return self.status
 def market_structure(self,s,t):return StructureState(symbol=s,timeframe=t,updated_at=datetime.now(UTC),trend=TrendState.BULLISH,confidence=.9)
 def candles(self,s,t,n):
  return tuple(Candle(symbol=s,timeframe=t,open_time=datetime(2026,1,1,tzinfo=UTC)+timedelta(minutes=i),open=Decimal(100+i),high=Decimal(102+i),low=Decimal(99+i),close=Decimal(101+i),volume=Decimal(1)) for i in range(220))
def test_scalper_rejects_excess_spread():
 async def run():
  d=D();d.tick=Tick(symbol='XAUUSDC',timestamp=datetime.now(UTC),bid=Decimal(1),ask=Decimal(1000));p=EMAPullbackScalper(d,EMAPullbackScalperConfiguration(pullback_atr_multiple=Decimal(100)));c=StrategyContext(evaluation_time=datetime.now(UTC),profile_name='x',enabled_symbols=['XAUUSDC'],market_data=d);assert await p.evaluate(c)==[]
 asyncio.run(run())
