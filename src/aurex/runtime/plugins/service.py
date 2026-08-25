from datetime import UTC, datetime

from aurex.core.events import DomainEvent
from aurex.core.utilities.identifiers import new_correlation_id


class PluginDiscoveryService:
 def __init__(self,loader,registry,strategy_registry,events=None,metrics=None):self.loader,self.registry,self.strategies,self.events,self.metrics=loader,registry,strategy_registry,events,metrics
 async def load(self,configuration):
  await self._event('plugin.discovery.started',{});discovered=[];enabled=[];disabled=[];rejected={}
  for plugin in self.loader.discover():
   pid=getattr(plugin.manifest,'plugin_id','unknown');discovered.append(pid)
   try:
    self.registry.register(plugin,enabled=False);await self._event('plugin.validated',{'plugin_id':pid})
    mode_ok=not configuration.execution_modes or not getattr(plugin.manifest,'supported_execution_modes',()) or any(mode in plugin.manifest.supported_execution_modes for mode in configuration.execution_modes)
    active=mode_ok and (pid in configuration.enabled_strategies or (configuration.default_strategy_state and pid not in configuration.disabled_strategies)) and pid not in configuration.disabled_strategies
    if configuration.maximum_enabled_strategies and len(enabled)>=configuration.maximum_enabled_strategies:active=False
    if active:
     self.registry.enable(pid);self.strategies.register(plugin);enabled.append(pid);self.metrics and self.metrics.increment('plugin_loaded');await self._event('plugin.loaded',{'plugin_id':pid});await self._event('plugin.enabled',{'plugin_id':pid})
    else:disabled.append(pid);await self._event('plugin.disabled',{'plugin_id':pid})
   except Exception as error:rejected[pid]=str(error);self.metrics and self.metrics.increment('plugin_rejected');await self._event('plugin.rejected',{'plugin_id':pid,'reason':str(error)})
  await self._event('plugin.discovery.completed',{'count':len(discovered)})
  from aurex.runtime.plugins.models import RuntimePluginReport
  return RuntimePluginReport(discovered=tuple(discovered),enabled=tuple(enabled),disabled=tuple(disabled),rejected=rejected)
 async def _event(self,event_type,payload):
  if self.events:await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=event_type,occurred_at=datetime.now(UTC),correlation_id=new_correlation_id(),payload=payload))
RuntimePluginLoader=PluginDiscoveryService
StrategyEnablementResolver=PluginDiscoveryService
