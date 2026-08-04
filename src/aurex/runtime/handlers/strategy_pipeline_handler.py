class StrategyPipelineHandler:
 def __init__(self,context_provider,orchestrator,account_id,timeframe):self.context_provider,self.orchestrator,self.account_id,self.timeframe=context_provider,orchestrator,account_id,timeframe
 async def __call__(self):await self.orchestrator.run(await self.context_provider.build(self.account_id,self.timeframe))
