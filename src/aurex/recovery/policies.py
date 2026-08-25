from datetime import timedelta

from pydantic import BaseModel, ConfigDict, Field


class RecoveryPolicy(BaseModel): model_config=ConfigDict(frozen=True);max_retries:int=Field(default=3,ge=0);cooldown:timedelta=timedelta(seconds=1);backoff_multiplier:float=Field(default=2,ge=1);timeout_seconds:float=Field(default=30,gt=0);escalate_after:int=Field(default=3,ge=1)
