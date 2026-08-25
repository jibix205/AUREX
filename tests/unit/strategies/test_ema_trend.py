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
 Timeframe,
)
from aurex.strategies import EMATrendConfiguration, EMATrendContinuation


class Data:
 def __init__(self):
  self.status=MarketIntelligenceSnapshot(symbol='XAUUSDC',observed_at=datetime.now(UTC),asset_class='metal',market_available=True,session_open=True,continuous_market=False,health=MarketHealth.HEALTHY,activity=MarketActivity.ACTIVE)
  self.caps=SymbolCapabilities(canonical_symbol='XAUUSDC',broker_symbol='XAUUSDC',asset_class='metal',point=Decimal('.01'),trading_allowed=True)
  self.tick=Tick(symbol='XAUUSDC',timestamp=datetime.now(UTC),bid=Decimal(300),ask=Decimal(301))
 def market_status(self,s):return self.status
 def symbol_capabilities(self,s):return self.caps
 def latest_tick(self,s):return self.tick
 def candles(self,s,t,n):
  base=Decimal(100) if t in (Timeframe.D1,Timeframe.H4,Timeframe.H1) else Decimal(200)
  return tuple(Candle(symbol=s,timeframe=t,open_time=datetime(2026,1,1,tzinfo=UTC)+timedelta(minutes=i),open=base+Decimal(i),high=base+Decimal(i)+2,low=base+Decimal(i)-1,close=base+Decimal(i)+1,volume=Decimal(1)) for i in range(220))
def test_ema_plugin_returns_deterministic_proposal_when_all_filters_align():
 async def run():
  data=Data();plugin=EMATrendContinuation(data, EMATrendConfiguration(pullback_atr_multiple=Decimal(100)));context=StrategyContext(evaluation_time=datetime.now(UTC),profile_name='demo',enabled_symbols=['XAUUSDC'],market_data=data)
  proposals=await plugin.evaluate(context);assert len(proposals)==1 and proposals[0].direction=='BUY'
 asyncio.run(run())
