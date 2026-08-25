from datetime import datetime

from pydantic import BaseModel, ConfigDict


class StrategySessionSnapshot(BaseModel):
 model_config=ConfigDict(frozen=True)
 symbol:str;broker_session_open:bool;continuous_market:bool;london_open:bool;new_york_open:bool;asia_open:bool;london_new_york_overlap:bool;rollover_active:bool;timezone:str;server_time:datetime;utc_time:datetime;observed_at:datetime
