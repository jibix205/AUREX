from decimal import Decimal

from aurex.strategy_data.models import *


class StrategyMarketDataProvider:
 """Read-only strategy data facade built from public cache/snapshot providers."""
 def __init__(self,cache,market_status,structure_state,session_provider=None):self.cache,self._market_status,self._structure_state,self._session_provider=cache,market_status,structure_state,session_provider
 def candles(self,symbol,timeframe,count):return self.cache.candles(symbol,timeframe,count)
 def latest_tick(self,symbol):return self.cache.latest_tick(symbol)
 def spread(self,symbol):
  tick=self.latest_tick(symbol);return tick.spread if tick else None
 def symbol_capabilities(self,symbol):return self.cache.metadata(symbol)
 def market_status(self,symbol):return self._market_status(symbol)
 def market_structure(self,symbol,timeframe):return self._structure_state(symbol,timeframe.value)
 def session(self,symbol):
  state=self.market_status(symbol);return bool(state and (state.session_open or state.continuous_market))
 def session_snapshot(self,symbol):
  if self._session_provider is None: raise RuntimeError("StrategySessionProvider is not configured.")
  return self._session_provider.session_snapshot(symbol)
 def current_price(self,symbol):
  tick=self.latest_tick(symbol);return (tick.bid+tick.ask)/Decimal(2) if tick else None
 def snapshot(self,symbol,timeframes):
  return StrategyMarketSnapshot(symbol=symbol,tick=self.latest_tick(symbol),spread=self.spread(symbol),capabilities=self.symbol_capabilities(symbol),status=self.market_status(symbol),timeframes=tuple(TimeframeMarketSnapshot(symbol=symbol,timeframe=t,candles=self.candles(symbol,t,500),structure=self.market_structure(symbol,t)) for t in timeframes))
