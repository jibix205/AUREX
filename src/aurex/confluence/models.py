from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ConfluenceRecommendation(StrEnum): STRONG='strong';MODERATE='moderate';WEAK='weak';CONFLICTED='conflicted'
class ConfluenceComponent(BaseModel): model_config=ConfigDict(frozen=True);name:str;score:float=Field(ge=0,le=1);explanation:str
class SupportResistanceObservation(BaseModel): model_config=ConfigDict(frozen=True);distance_score:float=Field(ge=0,le=1);agreement_score:float=Field(ge=0,le=1);cluster_strength:float=Field(ge=0,le=1)
class ConfluenceSnapshot(BaseModel):
 model_config=ConfigDict(frozen=True)
 timestamp:datetime;overall_score:float=Field(ge=0,le=1);trend_score:float;structure_score:float;support_score:float;premium_discount_score:float;session_score:float;volatility_score:float;news_score:float;component_explanations:dict[str,str];highest_confidence_timeframe:str|None=None;lowest_confidence_timeframe:str|None=None;recommendation:ConfluenceRecommendation=ConfluenceRecommendation.WEAK
