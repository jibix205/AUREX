from datetime import datetime, timedelta
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Impact(StrEnum): LOW='low';MEDIUM='medium';HIGH='high';CRITICAL='critical'
class EventStatus(StrEnum): SCHEDULED='scheduled';LIVE='live';COMPLETED='completed';CANCELLED='cancelled';UNKNOWN='unknown'
class ProviderHealth(StrEnum): HEALTHY='healthy';STALE='stale';FAILED='failed';UNAVAILABLE='unavailable';UNKNOWN='unknown'
class NewsEvent(BaseModel):
 model_config=ConfigDict(frozen=True)
 event_id:str;timestamp:datetime;country:str;currency:str;title:str;impact:Impact;previous:str|None=None;forecast:str|None=None;actual:str|None=None;source:str;status:EventStatus=EventStatus.SCHEDULED;affected_symbols:tuple[str,...]=()
class NewsPolicy(BaseModel):
 model_config=ConfigDict(frozen=True)
 before:timedelta=timedelta(minutes=30);after:timedelta=timedelta(minutes=30);minimum_impact:Impact=Impact.HIGH;currency_symbols:dict[str,tuple[str,...]]=Field(default_factory=dict)
class NewsSnapshot(BaseModel):
 model_config=ConfigDict(frozen=True)
 now:datetime;upcoming:tuple[NewsEvent,...]=();active:tuple[NewsEvent,...]=();highest_impact:Impact|None=None;affected_currencies:tuple[str,...]=();affected_symbols:tuple[str,...]=();news_allowed:bool=True;reason:str='';time_until_next:float|None=None;time_since_previous:float|None=None;provider_health:ProviderHealth=ProviderHealth.UNKNOWN;snapshot_at:datetime
