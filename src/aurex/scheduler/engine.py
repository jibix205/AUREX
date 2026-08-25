import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from time import perf_counter

from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry
from aurex.scheduler.models import *


class RuntimeScheduler:
 def __init__(self,events:EventBus,knowledge:KnowledgeBaseRepository,metrics:MetricsRegistry):self.events,self.knowledge,self.metrics=events,knowledge,metrics;self._jobs={};self._handlers={};self._state=SchedulerStatus.STOPPED;self._started=None;self._heartbeat=None
 async def register(self,job:SchedulerJob,handler:Callable[[],Awaitable[None]]):
  if job.job_id in self._jobs:raise ValueError('Duplicate job ID.')
  self._jobs[job.job_id]=job;self._handlers[job.job_id]=handler;await self._event(EventType.SCHEDULER_JOB_REGISTERED,job.correlation_id,{'job_id':job.job_id})
 async def remove(self,job_id):self._jobs.pop(job_id);self._handlers.pop(job_id);await self._event(EventType.SCHEDULER_JOB_REMOVED,'',{'job_id':job_id})
 def enable(self,job_id):self._jobs[job_id]=self._jobs[job_id].model_copy(update={'enabled':True})
 def disable(self,job_id):self._jobs[job_id]=self._jobs[job_id].model_copy(update={'enabled':False})
 async def start(self):self._state=SchedulerStatus.RUNNING;self._started=datetime.now(UTC);await self._event(EventType.SCHEDULER_STARTED,'',{})
 async def stop(self):self._state=SchedulerStatus.STOPPED;await self._event(EventType.SCHEDULER_STOPPED,'',{})
 async def pause(self):self._state=SchedulerStatus.PAUSED;await self._event(EventType.SCHEDULER_PAUSED,'',{})
 async def resume(self):self._state=SchedulerStatus.RUNNING;await self._event(EventType.SCHEDULER_RESUMED,'',{})
 async def run_due(self,now:datetime|None=None):
  if self._state is not SchedulerStatus.RUNNING:return []
  now=now or datetime.now(UTC);due=[x for x in self._jobs.values() if x.enabled and (x.next_run is None or x.next_run<=now)];rank={p:i for i,p in enumerate(SchedulerPriority)};out=[]
  for job in sorted(due,key=lambda x:(rank[x.priority],x.job_id)):out.append(await self.trigger(job.job_id,now))
  return out
 async def trigger(self,job_id,now:datetime|None=None):
  job=self._jobs[job_id];now=now or datetime.now(UTC);await self._event(EventType.SCHEDULER_JOB_STARTED,job.correlation_id,{'job_id':job_id})
  for retry in range(job.retry_limit+1):
   started=perf_counter()
   try:
    await asyncio.wait_for(self._handlers[job_id](),timeout=job.timeout_seconds);execution=JobExecution(execution_id=new_correlation_id(),job_id=job_id,started_at=now,completed_at=datetime.now(UTC),duration=(perf_counter()-started)*1000,success=True,retry_count=retry);return await self._finish(job,execution)
   except TimeoutError:error='timeout';timeout=True
   except Exception as exc:error=str(exc);timeout=False
   if retry<job.retry_limit:await self._event(EventType.SCHEDULER_JOB_RETRIED,job.correlation_id,{'job_id':job_id,'retry':retry+1});self.metrics.increment('scheduler.retry');continue
   execution=JobExecution(execution_id=new_correlation_id(),job_id=job_id,started_at=now,completed_at=datetime.now(UTC),duration=(perf_counter()-started)*1000,success=False,retry_count=retry,timeout=timeout,error=error);return await self._finish(job,execution)
 async def _finish(self,job,execution):
  next_run=execution.completed_at+job.interval;self._jobs[job.job_id]=job.model_copy(update={'last_run':execution.completed_at,'next_run':next_run,'last_duration':execution.duration,'last_status':SchedulerStatus.RUNNING if execution.success else SchedulerStatus.FAILED});self.knowledge.upsert_knowledge('job_execution_history',execution.execution_id,execution.model_dump(mode='json'),execution.completed_at,None,job.correlation_id);self.knowledge.upsert_knowledge('scheduler_history',execution.execution_id,execution.model_dump(mode='json'),execution.completed_at,None,job.correlation_id);self.metrics.increment('scheduler.jobs');self.metrics.increment('scheduler.timeout' if execution.timeout else 'scheduler.failed' if not execution.success else 'scheduler.completed');self.metrics.gauge('scheduler.execution_ms',execution.duration);await self._event(EventType.SCHEDULER_JOB_COMPLETED if execution.success else EventType.SCHEDULER_JOB_TIMEOUT if execution.timeout else EventType.SCHEDULER_JOB_FAILED,job.correlation_id,{'job_id':job.job_id});return execution
 async def snapshot(self):
  now=datetime.now(UTC);jobs=tuple(self._jobs.values());next_job=min((x for x in jobs if x.next_run),key=lambda x:x.next_run,default=None);out=SchedulerSnapshot(scheduler_state=self._state,registered_jobs=len(jobs),enabled_jobs=sum(x.enabled for x in jobs),running_jobs=0,failed_jobs=sum(x.last_status is SchedulerStatus.FAILED for x in jobs),heartbeat=self._heartbeat,uptime_seconds=(now-self._started).total_seconds() if self._started else 0,next_job=next_job.job_id if next_job else None,snapshot_timestamp=now);self.knowledge.upsert_knowledge('scheduler_snapshot',new_correlation_id(),out.model_dump(mode='json'),now);await self._event(EventType.SCHEDULER_SNAPSHOT_CREATED,'',{});return out
 async def _event(self,kind,corr,payload):await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=kind,occurred_at=datetime.now(UTC),correlation_id=corr or new_correlation_id(),payload=payload))
