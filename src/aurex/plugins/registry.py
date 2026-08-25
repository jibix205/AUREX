from datetime import UTC, datetime

from aurex.plugins.models import PluginRecord


class PluginRegistry:
 def __init__(self,checker):self.checker=checker;self._items={};self.history=[]
 def register(self,plugin,enabled=None):
  manifest=getattr(plugin,'manifest',None)
  if manifest is None:raise TypeError('Plugin manifest is required.')
  if manifest.plugin_id in self._items:raise ValueError('Duplicate plugin ID.')
  report=self.checker.check(manifest,self._items)
  if not report.compatible:raise ValueError(';'.join(report.reasons))
  self._items[manifest.plugin_id]=PluginRecord(manifest,plugin,manifest.enabled_by_default if enabled is None else enabled);self.history.append((datetime.now(UTC),'installed',manifest.plugin_id))
 def unregister(self,pid):self._items.pop(pid);self.history.append((datetime.now(UTC),'uninstalled',pid))
 def enable(self,pid):self._items[pid]=PluginRecord(self._items[pid].manifest,self._items[pid].plugin,True);self.history.append((datetime.now(UTC),'enabled',pid))
 def disable(self,pid):self._items[pid]=PluginRecord(self._items[pid].manifest,self._items[pid].plugin,False);self.history.append((datetime.now(UTC),'disabled',pid))
 def installed(self):return tuple(sorted(self._items.values(),key=lambda x:x.manifest.plugin_id))
 def enabled(self):return tuple(x for x in self.installed() if x.enabled)
