from datetime import datetime,timedelta
from enum import StrEnum
from pydantic import BaseModel,ConfigDict,Field
class SchedulerStatus(StrEnum): STARTING='starting';RUNNING='running';PAUSED='paused';STOPPED='stopped';FAILED='failed'
class SchedulerPriority(StrEnum): CRITICAL='critical';HIGH='high';NORMAL='normal';LOW='low';BACKGROUND='background'
class SchedulerJob(BaseModel): model_config=ConfigDict(frozen=True);job_id:str;job_name:str;category:str;priority:SchedulerPriority=SchedulerPriority.NORMAL;enabled:bool=True;interval:timedelta=timedelta(minutes=1);timeout_seconds:float=30;retry_limit:int=0;next_run:datetime|None=None;last_run:datetime|None=None;average_duration:float=0;last_duration:float=0;last_status:SchedulerStatus=SchedulerStatus.STOPPED;correlation_id:str=''
class JobExecution(BaseModel): model_config=ConfigDict(frozen=True);execution_id:str;job_id:str;started_at:datetime;completed_at:datetime;duration:float;success:bool;retry_count:int=0;timeout:bool=False;error:str|None=None
class SchedulerSnapshot(BaseModel): model_config=ConfigDict(frozen=True);scheduler_state:SchedulerStatus;registered_jobs:int;enabled_jobs:int;running_jobs:int;failed_jobs:int;heartbeat:datetime|None=None;uptime_seconds:float=0;next_job:str|None=None;snapshot_timestamp:datetime
