from importlib.metadata import entry_points

from aurex.plugins.models import CompatibilityReport, PluginManifest


class PluginCompatibilityChecker:
 def __init__(self,runtime_version='1.0.0',api_version='1'):self.runtime_version,self.api_version=runtime_version,api_version
 def check(self,manifest,installed=()):
  reasons=[]
  if manifest.compatible_runtime_versions and self.runtime_version not in manifest.compatible_runtime_versions:reasons.append('runtime_version_incompatible')
  if manifest.compatible_api_version!=self.api_version:reasons.append('api_version_incompatible')
  missing=set(manifest.dependencies)-set(installed)
  if missing:reasons.append('missing_dependencies:'+','.join(sorted(missing)))
  return CompatibilityReport(compatible=not reasons,plugin_id=manifest.plugin_id,reasons=tuple(reasons))
class PluginLoader:
 def __init__(self,checker=PluginCompatibilityChecker()):self.checker=checker
 def discover(self):
  found=[]
  for ep in entry_points(group='aurex.strategies'):
   plugin=ep.load()();manifest=getattr(plugin,'manifest',None)
   if not isinstance(manifest,PluginManifest):raise TypeError(f'Plugin {ep.name} has no valid manifest.')
   found.append(plugin)
  return tuple(sorted(found,key=lambda p:(getattr(p,'priority',100),p.manifest.plugin_id)))
