from collections.abc import Callable
from datetime import UTC, datetime
from time import perf_counter

from aurex.health.models import HealthComponent, HealthStatus

HealthCheck=Callable[[],HealthComponent]
def static_check(component_id:str,name:str,status:HealthStatus=HealthStatus.HEALTHY,message:str='healthy',details:dict[str,object]|None=None)->HealthCheck:
 def check()->HealthComponent:
  started=perf_counter();return HealthComponent(component_id=component_id,component_name=name,status=status,message=message,last_checked=datetime.now(UTC),latency_ms=(perf_counter()-started)*1000,details=details or {})
 return check
