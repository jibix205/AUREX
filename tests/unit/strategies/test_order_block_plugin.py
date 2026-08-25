from aurex.plugins import PluginCompatibilityChecker, PluginRegistry
from aurex.strategies import OrderBlockStrategy


class Data:pass
def test_order_block_plugin_registration_lifecycle():
 p=OrderBlockStrategy(Data());r=PluginRegistry(PluginCompatibilityChecker());r.register(p);r.enable('order_block');assert r.enabled()[0].manifest.plugin_id=='order_block';r.disable('order_block');assert not r.enabled()
