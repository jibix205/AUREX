from datetime import UTC, datetime


class PluginLifecycleManager:
 def __init__(self,registry,events=None,metrics=None,knowledge=None):self.registry,self.events,self.metrics,self.knowledge=registry,events,metrics,knowledge
 def install(self,plugin):self.registry.register(plugin);self._audit_sync('installed',plugin.manifest.plugin_id)
 def uninstall(self,pid):self.registry.unregister(pid);self._audit_sync('uninstalled',pid)
 def activate(self,pid):self.registry.enable(pid);self._audit_sync('enabled',pid)
 def deactivate(self,pid):self.registry.disable(pid);self._audit_sync('disabled',pid)
 def reload(self,pid):
  item=next(x for x in self.registry.installed() if x.manifest.plugin_id==pid)
  plugin=item.plugin
  if hasattr(plugin,'shutdown'): pass
  self.registry.history.append((datetime.now(UTC),'reload',pid));self._audit_sync('reload',pid)
 async def install_async(self,plugin):self.install(plugin);await self._publish('installed',plugin.manifest.plugin_id)
 async def uninstall_async(self,pid):self.uninstall(pid);await self._publish('uninstalled',pid)
 async def activate_async(self,pid):self.activate(pid);await self._publish('enabled',pid)
 async def deactivate_async(self,pid):self.deactivate(pid);await self._publish('disabled',pid)
 async def reload_async(self,pid):self.reload(pid);await self._publish('reload',pid)
 def audit_history(self):return tuple(self.registry.history)
 def _audit_sync(self,action,pid):
  now=datetime.now(UTC);self.metrics and self.metrics.increment(f'plugin.lifecycle.{action}')
  payload={'plugin_id':pid,'action':action,'timestamp':now.isoformat()}
  if self.knowledge and hasattr(self.knowledge,'upsert_knowledge'):self.knowledge.upsert_knowledge('plugin_lifecycle',f'{pid}:{action}:{now.isoformat()}',payload,now)
 async def _publish(self,action,pid):
  now=datetime.now(UTC);payload={'plugin_id':pid,'action':action,'timestamp':now.isoformat()}
  if self.events:
   from aurex.core.events import DomainEvent
   from aurex.core.utilities.identifiers import new_correlation_id
   await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=f'plugin.lifecycle.{action}',occurred_at=now,correlation_id=new_correlation_id(),payload=payload))
