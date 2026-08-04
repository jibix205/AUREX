class StructureUpdateHandler:
 def __init__(self,cache,engine,symbols,timeframes,account_id):self.cache,self.engine,self.symbols,self.timeframes,self.account_id=cache,engine,tuple(symbols),tuple(timeframes),account_id
 async def __call__(self):
  for symbol in self.symbols:
   for timeframe in self.timeframes:
    candles=self.cache.candles(symbol,timeframe,1)
    if candles:await self.engine.process(candles[-1],self.account_id)
