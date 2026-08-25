from aurex.plugins import PluginCompatibilityChecker, PluginRegistry
from aurex.strategies import LiquiditySweepStrategy


class Data:pass
def test_liquidity_plugin_registration_lifecycle():
 p=LiquiditySweepStrategy(Data());r=PluginRegistry(PluginCompatibilityChecker());r.register(p);r.enable('liquidity_sweep');assert r.enabled()[0].manifest.plugin_id=='liquidity_sweep';r.disable('liquidity_sweep');assert not r.enabled()
