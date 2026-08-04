from datetime import timedelta
from datetime import UTC,datetime
from aurex.core.events import DomainEvent,EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.scheduler import SchedulerJob
from aurex.runtime.models import ScheduleType
class RuntimeComposer:
 def __init__(self,registry,scheduler,handlers,events=None,knowledge=None,metrics=None,profile=None):self.registry,self.scheduler,self.handlers,self.events,self.knowledge,self.metrics,self.profile=registry,scheduler,handlers,events,knowledge,metrics,profile
 async def register_schedules(self):
  for service in self.registry.ordered():
   if not service.enabled or service.schedule_type is ScheduleType.MANUAL:continue
   handler=self.handlers.get(service.service_id)
   if handler is None:continue
   job=SchedulerJob(job_id=service.service_id,job_name=service.service_name,category=service.metadata.get('category','cleanup'),priority=service.priority,enabled=True,interval=timedelta(seconds=service.interval_seconds),timeout_seconds=service.timeout_seconds,retry_limit=service.retry_policy,correlation_id=service.service_id)
   await self.scheduler.register(job,handler)
   if self.knowledge:self.knowledge.upsert_knowledge('runtime_schedule',service.service_id,service.model_dump(mode='json'),datetime.now(UTC),None,service.service_id)
   if self.metrics:self.metrics.increment('runtime.services_registered');self.metrics.gauge('runtime.registry_size',len(self.registry.ordered()))
   if self.events:await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=EventType.RUNTIME_SCHEDULE_REGISTERED,occurred_at=datetime.now(UTC),correlation_id=service.service_id,payload={'service_id':service.service_id}))
