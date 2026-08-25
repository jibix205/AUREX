from aurex.plugins import PluginCompatibilityChecker, PluginRegistry
from aurex.strategies import CHOCHContinuation


class Data:pass
def test_choch_plugin_manifest_registry_lifecycle():
 p=CHOCHContinuation(Data());r=PluginRegistry(PluginCompatibilityChecker());r.register(p);r.enable('choch_continuation');assert r.enabled()[0].manifest.plugin_id=='choch_continuation';r.disable('choch_continuation');assert not r.enabled()
