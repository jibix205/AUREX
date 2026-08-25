from aurex.plugins import PluginCompatibilityChecker, PluginRegistry
from aurex.strategies import FairValueGapStrategy


class Data:pass
def test_fvg_plugin_manifest_and_lifecycle():
 p=FairValueGapStrategy(Data());r=PluginRegistry(PluginCompatibilityChecker());r.register(p);r.enable('fair_value_gap');assert r.enabled()[0].manifest.plugin_id=='fair_value_gap';r.disable('fair_value_gap');assert not r.enabled()
