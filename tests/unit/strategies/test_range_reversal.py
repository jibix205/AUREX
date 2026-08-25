from aurex.plugins import PluginCompatibilityChecker, PluginRegistry
from aurex.strategies import RangeReversalStrategy


class Data:pass
def test_range_plugin_manifest_and_lifecycle():
 p=RangeReversalStrategy(Data());r=PluginRegistry(PluginCompatibilityChecker());r.register(p);r.enable('range_reversal');assert r.enabled()[0].manifest.plugin_id=='range_reversal';r.disable('range_reversal');assert not r.enabled()
