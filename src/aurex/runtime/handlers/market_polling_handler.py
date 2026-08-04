class MarketPollingHandler:
 def __init__(self,engine,gateway,symbols,account_id):self.engine,self.gateway,self.symbols,self.account_id=engine,gateway,tuple(symbols),account_id
 async def __call__(self):await self.engine.poll_once(self.gateway,self.symbols,self.account_id)
