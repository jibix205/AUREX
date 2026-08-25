from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from aurex.scheduler import SchedulerPriority


class ScheduleType(StrEnum): STARTUP='startup';INTERVAL='interval';DAILY='daily';WEEKLY='weekly';MONTHLY='monthly';MANUAL='manual'
class ServiceSchedule(BaseModel): model_config=ConfigDict(frozen=True);schedule_type:ScheduleType;interval_seconds:float|None=None
class ServiceRegistration(BaseModel): model_config=ConfigDict(frozen=True);service_id:str;service_name:str;enabled:bool=True;priority:SchedulerPriority=SchedulerPriority.NORMAL;schedule_type:ScheduleType=ScheduleType.INTERVAL;interval_seconds:float=60;timeout_seconds:float=30;retry_policy:int=0;startup_order:int=100;metadata:dict[str,str|float|int|bool]=Field(default_factory=dict)
class RuntimeProfile(BaseModel): model_config=ConfigDict(frozen=True);profile_name:str;version:str;enabled_services:tuple[str,...]=();scheduler_configuration:dict[str,str|float|int|bool]=Field(default_factory=dict);startup_order:tuple[str,...]=();default_polling_intervals:dict[str,float]=Field(default_factory=dict)
class RuntimeConfigurationSnapshot(BaseModel): model_config=ConfigDict(frozen=True);timestamp:datetime;profile:RuntimeProfile;services:tuple[ServiceRegistration,...];correlation_id:str
