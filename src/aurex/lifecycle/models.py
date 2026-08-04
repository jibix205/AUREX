"""Immutable lifecycle policy, monitoring, recommendation, and state models."""
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from pydantic import BaseModel, ConfigDict, Field
from aurex.execution.models import PositionSnapshot
from aurex.market.models import MarketIntelligenceSnapshot
from aurex.risk.models import RiskDecision
class PositionLifecycleState(StrEnum): OPEN='open'; PROTECTED='protected'; BREAK_EVEN='break_even'; TRAILING='trailing'; PARTIAL_CLOSE='partial_close'; SCALED_IN='scaled_in'; SCALED_OUT='scaled_out'; CLOSED='closed'
class LifecycleAction(StrEnum): NONE='none'; BREAK_EVEN='break_even'; TRAIL='trail'; PARTIAL_CLOSE='partial_close'; SCALE_IN='scale_in'; SCALE_OUT='scale_out'; MODIFY='modify'; CLOSE='close'
class BreakEvenState(BaseModel): model_config=ConfigDict(frozen=True); activated:bool=False; stop_loss:Decimal|None=None; activated_at:datetime|None=None
class TrailingStopState(BaseModel): model_config=ConfigDict(frozen=True); active:bool=False; stop_loss:Decimal|None=None; updated_at:datetime|None=None
class PartialCloseState(BaseModel): model_config=ConfigDict(frozen=True); completed_percentages:tuple[Decimal,...]=()
class ScalingState(BaseModel): model_config=ConfigDict(frozen=True); scale_in_count:int=0; scale_out_count:int=0
class LifecyclePolicy(BaseModel):
 model_config=ConfigDict(frozen=True)
 break_even_trigger:Decimal=Decimal('0'); break_even_lock_in:Decimal=Decimal('0'); trailing_distance:Decimal|None=None; partial_percentages:tuple[Decimal,...]=(); scale_in_enabled:bool=False; scale_out_enabled:bool=False; require_healthy_market:bool=True; require_open_session:bool=True
class LifecycleRequest(BaseModel):
 model_config=ConfigDict(frozen=True)
 position:PositionSnapshot; current_price:Decimal=Field(gt=0); market:MarketIntelligenceSnapshot; policy:LifecyclePolicy; correlation_id:str; scale_risk_decision:RiskDecision|None=None
class LifecycleDecision(BaseModel):
 model_config=ConfigDict(frozen=True)
 action:LifecycleAction; approved:bool; explanation:str; target_stop_loss:Decimal|None=None; close_volume:Decimal|None=None
class LifecycleResult(BaseModel):
 model_config=ConfigDict(frozen=True)
 result_id:str; timestamp:datetime; position_id:str; state:PositionLifecycleState; action:LifecycleAction; success:bool; explanation:str; broker_response:dict[str,object]=Field(default_factory=dict)
