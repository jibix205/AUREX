from aurex.plugins import PluginCompatibilityChecker, PluginRegistry
from aurex.strategies import VolatilityBreakoutStrategy


class Data:pass
def test_volatility_plugin_manifest_and_lifecycle():
 p=VolatilityBreakoutStrategy(Data());r=PluginRegistry(PluginCompatibilityChecker());r.register(p);r.enable('volatility_breakout');assert r.enabled()[0].manifest.plugin_id=='volatility_breakout';r.disable('volatility_breakout');assert not r.enabled()
