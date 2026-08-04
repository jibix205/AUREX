from datetime import UTC,datetime
from time import perf_counter
from aurex.core.events import DomainEvent,EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.health.checks import HealthCheck
from aurex.health.models import HealthComponent,HealthSnapshot,HealthStatus
from aurex.health.recovery import RecoveryCoordinator
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry
class SystemHealthMonitor:
 def __init__(self,checks:tuple[HealthCheck,...],events:EventBus,knowledge:KnowledgeBaseRepository,metrics:MetricsRegistry,recovery:RecoveryCoordinator|None=None):self.checks,self.events,self.knowledge,self.metrics,self.recovery=checks,events,knowledge,metrics,recovery or RecoveryCoordinator();self._started=datetime.now(UTC);self._last_heartbeat=None;self._heartbeat_timed_out=False
 async def run(self,account_id:str|None=None)->HealthSnapshot:
  started=perf_counter();components=tuple(check() for check in self.checks);overall=self._overall(components);now=datetime.now(UTC);mapping={x.component_id:x.status for x in components};out=HealthSnapshot(snapshot_id=new_correlation_id(),timestamp=now,overall_status=overall,cpu_status=mapping.get('cpu',HealthStatus.UNKNOWN),memory_status=mapping.get('memory',HealthStatus.UNKNOWN),disk_status=mapping.get('disk',HealthStatus.UNKNOWN),broker_status=mapping.get('broker',HealthStatus.UNKNOWN),market_data_status=mapping.get('market_data',HealthStatus.UNKNOWN),database_status=mapping.get('database',HealthStatus.UNKNOWN),scheduler_status=mapping.get('scheduler',HealthStatus.UNKNOWN),event_bus_status=mapping.get('event_bus',HealthStatus.UNKNOWN),knowledge_base_status=mapping.get('knowledge_base',HealthStatus.UNKNOWN),telegram_status=mapping.get('telegram',HealthStatus.UNKNOWN),news_provider_status=mapping.get('news_provider',HealthStatus.UNKNOWN),uptime_seconds=(now-self._started).total_seconds(),active_alerts=tuple(x.message for x in components if x.status is not HealthStatus.HEALTHY),components=components)
  self.knowledge.upsert_knowledge('health_snapshot',out.snapshot_id,out.model_dump(mode='json'),now,account_id);self.knowledge.upsert_knowledge('health_history',out.snapshot_id,out.model_dump(mode='json'),now,account_id);self.metrics.increment('health.snapshots');self.metrics.increment(f'health.{overall}');self.metrics.gauge('health.latency_ms',(perf_counter()-started)*1000);self.metrics.gauge('system.uptime_seconds',out.uptime_seconds)
  for x in components:self.metrics.gauge(f'component.{x.component_id}',list(HealthStatus).index(x.status))
  await self._event(EventType.HEALTH_SNAPSHOT_CREATED,account_id,{'status':overall});await self._event(EventType.HEALTH_UPDATED,account_id,{'status':overall});await self._event({HealthStatus.HEALTHY:EventType.HEALTH_HEALTHY,HealthStatus.WARNING:EventType.HEALTH_WARNING,HealthStatus.CRITICAL:EventType.HEALTH_CRITICAL,HealthStatus.OFFLINE:EventType.HEALTH_OFFLINE}.get(overall,EventType.HEALTH_UPDATED),account_id,{})
  for r in self.recovery.recommend(components):self.knowledge.upsert_knowledge('recovery_recommendation',new_correlation_id(),r.model_dump(mode='json'),now,account_id);await self._event(EventType.HEALTH_RECOVERY_RECOMMENDED,account_id,r.model_dump(mode='json'))
  return out
 async def heartbeat(self,account_id:str|None=None,timeout_seconds:float=60)->None:
  now=datetime.now(UTC);timed_out=self._last_heartbeat is not None and (now-self._last_heartbeat).total_seconds()>timeout_seconds;kind=EventType.HEARTBEAT_STARTED if self._last_heartbeat is None else EventType.HEARTBEAT_TIMEOUT if timed_out else EventType.HEARTBEAT_RESTORED if self._heartbeat_timed_out else EventType.HEARTBEAT_UPDATED;self._heartbeat_timed_out=timed_out;self._last_heartbeat=now;self.metrics.gauge('heartbeat.interval_ms',0);self.metrics.increment('heartbeat.timeout_count' if kind is EventType.HEARTBEAT_TIMEOUT else 'heartbeat.updates');await self._event(kind,account_id,{})
 @staticmethod
 def _overall(parts):
  values=[x.status for x in parts];return HealthStatus.OFFLINE if HealthStatus.OFFLINE in values else HealthStatus.CRITICAL if HealthStatus.CRITICAL in values else HealthStatus.WARNING if HealthStatus.WARNING in values else HealthStatus.HEALTHY if values else HealthStatus.UNKNOWN
 async def _event(self,kind,account,payload):await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=kind,occurred_at=datetime.now(UTC),correlation_id=new_correlation_id(),account_id=account,payload=payload))
