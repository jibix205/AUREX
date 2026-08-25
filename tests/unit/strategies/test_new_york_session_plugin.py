from aurex.plugins import PluginCompatibilityChecker, PluginRegistry
from aurex.strategies import NewYorkSessionMomentum


class Data:pass
def test_new_york_plugin_manifest_and_lifecycle():
 p=NewYorkSessionMomentum(Data());r=PluginRegistry(PluginCompatibilityChecker());r.register(p);r.enable('new_york_session_momentum');assert r.enabled()[0].manifest.plugin_id=='new_york_session_momentum';r.disable('new_york_session_momentum');assert not r.enabled()
