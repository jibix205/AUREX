import pytest

from aurex.plugins import PluginCompatibilityChecker, PluginManifest, PluginRegistry


class P:
 priority=1
 manifest=PluginManifest(plugin_id='p',name='P',version='1',compatible_runtime_versions=('1.0.0',))
def test_plugin_registry_and_compatibility():
 r=PluginRegistry(PluginCompatibilityChecker());r.register(P());assert not r.enabled();r.enable('p');assert r.enabled()[0].manifest.plugin_id=='p'
 with pytest.raises(ValueError):r.register(P())
