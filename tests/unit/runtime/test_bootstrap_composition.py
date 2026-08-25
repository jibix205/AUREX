import asyncio
from types import SimpleNamespace

from aurex.runtime.bootstrap_composition import RuntimeBootstrapComposer


class E:
 async def publish(self,x):pass
class PS:
 async def load(self,c):return SimpleNamespace(enabled=(),rejected={})
class S:
 async def register(self,*x):self.job=x
class P:
 profile_name='p';enabled_strategy_plugins=();disabled_strategies=();strategy_priority_overrides={};maximum_enabled_strategies=0;default_strategy_state=False;strategy_evaluation_interval=1
def test_bootstrap_composes_pipeline_and_registers_scheduler_job():
 async def run():
  s=S();p,r=await RuntimeBootstrapComposer(E()).compose(P(),PS(),None,None,None,None,None,None,None,None,lambda *x:None,lambda *x:None,lambda *x:None,s);assert s.job[0].job_id=='trading_pipeline'
 asyncio.run(run())
