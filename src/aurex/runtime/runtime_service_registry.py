"""Registers deterministic runtime handlers via the public composer."""
from aurex.runtime.models import ScheduleType, ServiceRegistration
from aurex.scheduler import SchedulerPriority


class DefaultRuntimeServiceRegistry:
 def __init__(self,registry):self.registry=registry
 def register(self,handlers):
  definitions=(('market_poll','Market polling',SchedulerPriority.CRITICAL,1,'market_poll'),('market_structure','Structure update',SchedulerPriority.HIGH,1,'market_structure'),('strategy_cycle','Strategy pipeline',SchedulerPriority.NORMAL,1,'strategy_cycle'))
  for sid,name,priority,interval,category in definitions:
   if sid in handlers:self.registry.register(ServiceRegistration(service_id=sid,service_name=name,priority=priority,schedule_type=ScheduleType.INTERVAL,interval_seconds=interval,metadata={'category':category}))
