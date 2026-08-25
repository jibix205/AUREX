"""MT5 infrastructure-only market-data adapter implementing MarketDataGateway."""
import asyncio
from collections.abc import Mapping
from datetime import UTC, datetime
from decimal import Decimal

from aurex.market.models import Candle, Tick, Timeframe


class MT5MarketDataAdapter:
 def __init__(self,gateway,canonical_to_broker:Mapping[str,str],retries:int=3,timeout:float=5):self._gateway,self._symbols,self._retries,self._timeout=gateway,dict(canonical_to_broker),retries,timeout
 async def latest_tick(self,symbol:str)->Tick|None:
  return (await self.latest_ticks([symbol]) or [None])[0]
 async def latest_ticks(self,symbols):
  async def read():
   values=[]
   for canonical in symbols:
    raw=self._gateway.market_tick(self._symbols[canonical])
    if raw:values.append(Tick(symbol=canonical,timestamp=datetime.fromtimestamp(int(raw['time']),UTC),bid=Decimal(str(raw['bid'])),ask=Decimal(str(raw['ask'])),volume=Decimal(str(raw.get('volume',0)))))
   return values
  for attempt in range(self._retries):
   try:return await asyncio.wait_for(read(),self._timeout)
   except Exception:
    if attempt+1==self._retries:raise
    await self.reconnect()
  return []
 async def historical_candles(self,symbol,timeframe:Timeframe,count:int):
  raw=self._gateway.market_rates(self._symbols[symbol],timeframe.value,count)
  return [Candle(symbol=symbol,timeframe=timeframe,open_time=datetime.fromtimestamp(int(x['time']),UTC),open=Decimal(str(x['open'])),high=Decimal(str(x['high'])),low=Decimal(str(x['low'])),close=Decimal(str(x['close'])),volume=Decimal(str(x.get('tick_volume',0)))) for x in raw]
 async def reconnect(self):
  if not self._gateway.initialize():raise ConnectionError(self._gateway.last_error())
