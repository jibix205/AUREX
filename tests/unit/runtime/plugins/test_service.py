import asyncio

from aurex.orchestration import StrategyRegistry
from aurex.plugins import PluginCompatibilityChecker, PluginManifest, PluginRegistry
from aurex.runtime.plugins import PluginDiscoveryService, RuntimeStrategyConfiguration


class P:
 strategy_id='p';priority=1;manifest=PluginManifest(plugin_id='p',name='P',version='1',compatible_runtime_versions=('1.0.0',))
 async def initialize(self,c):return None
 async def shutdown(self):return None
 async def evaluate(self,c):return []
class Loader:
 def discover(self):return (P(),)
def test_profile_enablement_registers_only_enabled_plugins():
 async def run():
  s=StrategyRegistry();report=await PluginDiscoveryService(Loader(),PluginRegistry(PluginCompatibilityChecker()),s).load(RuntimeStrategyConfiguration(enabled_strategies=('p',)));assert report.enabled==('p',) and s.enabled()[0].strategy_id=='p'
 asyncio.run(run())
