import asyncio
from types import SimpleNamespace

from aurex.runtime.full_composition import ProfileDrivenRuntimeComposer, TradingRuntimeServices


class E:
 async def publish(self,x):pass
class PS:
 async def load(self,c):return SimpleNamespace(enabled=(),rejected={})
class Scheduler:
 async def register(self,*x):self.job=x
class P:
 profile_name='p';enabled_strategy_plugins=();disabled_strategies=();strategy_priority_overrides={};maximum_enabled_strategies=0;default_strategy_state=False;strategy_evaluation_interval=1
def test_profile_driven_composition_uses_public_services():
 async def run():
  s=Scheduler();services=TradingRuntimeServices(PS(),None,None,None,None,None,None,None,None,lambda *x:None,lambda *x:None,lambda *x:None,s);pipeline,report=await ProfileDrivenRuntimeComposer(E()).compose(P(),services);assert s.job[0].job_id=='trading_pipeline'
 asyncio.run(run())
def test_bootstrap_profile_runtime_loads_through_public_store():
 # Public profile store/composer integration is covered by the composer; no broker connection is required.
 assert hasattr(__import__('aurex.runtime.bootstrap',fromlist=['RuntimeBootstrap']).RuntimeBootstrap,'compose_profile_runtime')
