from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class RuntimeStatus(StrEnum): STARTING='starting';INITIALIZING='initializing';RUNNING='running';STOPPING='stopping';STOPPED='stopped';FAILED='failed'
class RuntimeComponent(BaseModel): model_config=ConfigDict(frozen=True);component_id:str;initialized:bool;message:str=''
class RuntimeSnapshot(BaseModel): model_config=ConfigDict(frozen=True);runtime_status:RuntimeStatus;startup_timestamp:datetime|None=None;uptime_seconds:float=Field(default=0,ge=0);initialized_components:tuple[RuntimeComponent,...]=();failed_components:tuple[RuntimeComponent,...]=();enabled_modules:tuple[str,...]=();version:str;correlation_id:str;snapshot_timestamp:datetime
