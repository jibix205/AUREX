from aurex.plugins import PluginCompatibilityChecker, PluginRegistry
from aurex.strategies import BOSMarketStructure


class Data: pass
def test_bos_plugin_manifest_and_registry_lifecycle():
 plugin=BOSMarketStructure(Data());registry=PluginRegistry(PluginCompatibilityChecker());registry.register(plugin);assert registry.installed()[0].manifest.plugin_id=='bos_market_structure';registry.enable('bos_market_structure');assert registry.enabled()[0].plugin is plugin;registry.disable('bos_market_structure');assert not registry.enabled()
