from pydantic import BaseModel, ConfigDict


class NotificationConfiguration(BaseModel):
 model_config=ConfigDict(frozen=True)
 enabled:bool=False
 chat_ids:tuple[str,...]=()
 retries:int=3
 silent:bool=False
 critical_only:bool=False
 categories:tuple[str,...]=()
 trade_alerts:bool=False
 system_alerts:bool=True
 chart_alerts:bool=False
 daily_digest:bool=False
class RuntimeNotification(BaseModel): model_config=ConfigDict(frozen=True);event_type:str;message:str;severity:str='info'
