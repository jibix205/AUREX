from datetime import UTC, datetime

from aurex.core.utilities.identifiers import new_correlation_id
from aurex.runtime.models import *


class RuntimeServiceRegistry:
 def __init__(self):self._services={}
 def register(self,service:ServiceRegistration):
  if service.service_id in self._services:raise ValueError('Duplicate service ID.')
  self._services[service.service_id]=service
 def enable(self,service_id):self._services[service_id]=self._services[service_id].model_copy(update={'enabled':True})
 def disable(self,service_id):self._services[service_id]=self._services[service_id].model_copy(update={'enabled':False})
 def get(self,service_id):return self._services[service_id]
 def ordered(self):return tuple(sorted(self._services.values(),key=lambda x:(x.startup_order,x.service_id)))
 def snapshot(self,profile):return RuntimeConfigurationSnapshot(timestamp=datetime.now(UTC),profile=profile,services=self.ordered(),correlation_id=new_correlation_id())
