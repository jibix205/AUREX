"""Scheduler-compatible public handler for RuntimeTradingPipeline."""
class RuntimeTradingPipelineHandler:
 def __init__(self,pipeline):self.pipeline=pipeline;self.last_result=None
 async def __call__(self):self.last_result=await self.pipeline.run();return self.last_result
