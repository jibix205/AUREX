from aurex.plugins import PluginCompatibilityChecker, PluginRegistry
from aurex.strategies import LondonSessionMomentum


class Data:pass
def test_london_plugin_manifest_and_lifecycle():
 p=LondonSessionMomentum(Data());r=PluginRegistry(PluginCompatibilityChecker());r.register(p);r.enable('london_session_momentum');assert r.enabled()[0].manifest.plugin_id=='london_session_momentum';r.disable('london_session_momentum');assert not r.enabled()
