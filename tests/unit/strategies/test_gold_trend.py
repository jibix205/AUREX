from aurex.plugins import PluginCompatibilityChecker, PluginRegistry
from aurex.strategies import GoldTrendStrategy


class Data:pass
def test_gold_trend_plugin_registration_lifecycle():
 p=GoldTrendStrategy(Data());r=PluginRegistry(PluginCompatibilityChecker());r.register(p);r.enable('gold_trend');assert r.enabled()[0].manifest.plugin_id=='gold_trend';r.disable('gold_trend');assert not r.enabled()
