import inspect
from datetime import UTC, datetime
from time import perf_counter

from aurex.app.models import RuntimeComponent, RuntimeSnapshot, RuntimeStatus
from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry


class ApplicationBootstrap:
 """Dependency-injected composition root; it contains no broker/business implementation."""
 def __init__(self,components:dict[str,object],events:EventBus,knowledge:KnowledgeBaseRepository,metrics:MetricsRegistry,version:str='1.0.0'):
  self.components,self.events,self.knowledge,self.metrics,self.version=components,events,knowledge,metrics,version;self.status=RuntimeStatus.STOPPED;self.started_at=None;self.correlation_id=new_correlation_id();self._initialized=[];self._failed=[]
 async def initialize(self)->RuntimeSnapshot:
  self.status=RuntimeStatus.INITIALIZING;await self._event(EventType.RUNTIME_INITIALIZING)
  for name,component in self.components.items():
   try:
    fn=getattr(component,'initialize',None)
    if fn:
     result=fn();
     if inspect.isawaitable(result):await result
    self._initialized.append(RuntimeComponent(component_id=name,initialized=True))
   except Exception as error:
    self._failed.append(RuntimeComponent(component_id=name,initialized=False,message=str(error)));self.status=RuntimeStatus.FAILED;self.metrics.increment('runtime.failures');await self._event(EventType.RUNTIME_FAILED);return await self.snapshot()
  return await self.snapshot()
 async def start(self)->RuntimeSnapshot:
  started=perf_counter();self.status=RuntimeStatus.STARTING;self.started_at=datetime.now(UTC);snapshot=await self.initialize()
  if self.status is RuntimeStatus.FAILED:return snapshot
  for component in self.components.values():
   fn=getattr(component,'start',None)
   if fn:
    result=fn();
    if inspect.isawaitable(result):await result
  self.status=RuntimeStatus.RUNNING;self.metrics.increment('runtime.startups');self.metrics.gauge('runtime.startup_ms',(perf_counter()-started)*1000);await self._event(EventType.RUNTIME_STARTED);return await self.snapshot()
 async def stop(self)->RuntimeSnapshot:
  self.status=RuntimeStatus.STOPPING;await self._event(EventType.RUNTIME_STOPPING)
  for component in reversed(tuple(self.components.values())):
   fn=getattr(component,'stop',None)
   if fn:
    result=fn();
    if inspect.isawaitable(result):await result
  self.status=RuntimeStatus.STOPPED;self.metrics.increment('runtime.shutdowns');await self._event(EventType.RUNTIME_STOPPED);return await self.snapshot()
 async def snapshot(self)->RuntimeSnapshot:
  now=datetime.now(UTC);out=RuntimeSnapshot(runtime_status=self.status,startup_timestamp=self.started_at,uptime_seconds=(now-self.started_at).total_seconds() if self.started_at else 0,initialized_components=tuple(self._initialized),failed_components=tuple(self._failed),enabled_modules=tuple(self.components),version=self.version,correlation_id=self.correlation_id,snapshot_timestamp=now);self.knowledge.upsert_knowledge('runtime_snapshot',new_correlation_id(),out.model_dump(mode='json'),now,None,self.correlation_id);self.knowledge.upsert_knowledge('runtime_history',new_correlation_id(),out.model_dump(mode='json'),now,None,self.correlation_id);self.metrics.gauge('runtime.uptime_seconds',out.uptime_seconds);await self._event(EventType.RUNTIME_SNAPSHOT_CREATED);return out
 async def _event(self,kind):await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=kind,occurred_at=datetime.now(UTC),correlation_id=self.correlation_id,payload={'status':self.status,'version':self.version}))
