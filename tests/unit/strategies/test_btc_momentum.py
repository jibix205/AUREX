from aurex.plugins import PluginCompatibilityChecker, PluginRegistry
from aurex.strategies import BTCMomentumStrategy


class Data:pass
def test_btc_momentum_plugin_registration_lifecycle():
 p=BTCMomentumStrategy(Data());r=PluginRegistry(PluginCompatibilityChecker());r.register(p);r.enable('btc_momentum');assert r.enabled()[0].manifest.plugin_id=='btc_momentum';r.disable('btc_momentum');assert not r.enabled()
