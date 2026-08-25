from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class HealthStatus(StrEnum): HEALTHY='healthy';WARNING='warning';CRITICAL='critical';OFFLINE='offline';UNKNOWN='unknown'
class HealthComponent(BaseModel): model_config=ConfigDict(frozen=True);component_id:str;component_name:str;status:HealthStatus;message:str;last_checked:datetime;latency_ms:float|None=Field(default=None,ge=0);details:dict[str,object]=Field(default_factory=dict)
class HealthSnapshot(BaseModel):
 model_config=ConfigDict(frozen=True)
 snapshot_id:str;timestamp:datetime;overall_status:HealthStatus;cpu_status:HealthStatus=HealthStatus.UNKNOWN;memory_status:HealthStatus=HealthStatus.UNKNOWN;disk_status:HealthStatus=HealthStatus.UNKNOWN;broker_status:HealthStatus=HealthStatus.UNKNOWN;market_data_status:HealthStatus=HealthStatus.UNKNOWN;database_status:HealthStatus=HealthStatus.UNKNOWN;scheduler_status:HealthStatus=HealthStatus.UNKNOWN;event_bus_status:HealthStatus=HealthStatus.UNKNOWN;knowledge_base_status:HealthStatus=HealthStatus.UNKNOWN;telegram_status:HealthStatus=HealthStatus.UNKNOWN;news_provider_status:HealthStatus=HealthStatus.UNKNOWN;uptime_seconds:float=0;active_alerts:tuple[str,...]=();components:tuple[HealthComponent,...]=()
class RecoveryRecommendation(BaseModel): model_config=ConfigDict(frozen=True);timestamp:datetime;component_id:str;action:str;reason:str;priority:HealthStatus
