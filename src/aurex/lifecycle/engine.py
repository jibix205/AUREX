"""Trade Lifecycle Engine; manages existing positions through UniversalExecutionEngine only."""
from datetime import UTC,datetime
from decimal import Decimal
from time import perf_counter
from aurex.core.events import DomainEvent,EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.execution import UniversalExecutionEngine
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.lifecycle import breakeven,trailing,scaling
from aurex.lifecycle.models import *
from aurex.lifecycle.monitor import LifecycleMonitor
from aurex.observability import MetricsRegistry
class TradeLifecycleEngine:
 def __init__(self,execution:UniversalExecutionEngine,events:EventBus,knowledge:KnowledgeBaseRepository,metrics:MetricsRegistry,monitor:LifecycleMonitor|None=None)->None:
  self._execution,self._events,self._knowledge,self._metrics,self._monitor=execution,events,knowledge,metrics,monitor or LifecycleMonitor();self._states:dict[str,PositionLifecycleState]={};self._be:dict[str,BreakEvenState]={};self._trail:dict[str,TrailingStopState]={};self._partial:dict[str,PartialCloseState]={};self._scale:dict[str,ScalingState]={}
 async def monitor(self,request:LifecycleRequest)->LifecycleDecision:return self._monitor.evaluate(request)
 async def apply_break_even(self,request:LifecycleRequest)->LifecycleResult:
  return await self._modify(request,breakeven.recommend(request.position,request.current_price,request.policy),PositionLifecycleState.BREAK_EVEN,EventType.POSITION_BREAK_EVEN)
 async def apply_trailing(self,request:LifecycleRequest)->LifecycleResult:
  return await self._modify(request,trailing.recommend(request.position,request.current_price,request.policy),PositionLifecycleState.TRAILING,EventType.POSITION_TRAILING)
 async def partial_close(self,request:LifecycleRequest,percentage:Decimal)->LifecycleResult:
  done=self._partial.get(request.position.position_id,PartialCloseState()).completed_percentages; decision=scaling.partial(request.position,percentage,done)
  if not decision.approved:return await self._result(request,PositionLifecycleState.OPEN,decision,False,{})
  result=await self._execution.close(request.position.account_id,request.position.position_id,request.correlation_id,decision.close_volume)
  success=result.status.value in {'closed','partial'}
  if success:self._partial[request.position.position_id]=PartialCloseState(completed_percentages=done+(percentage,));return await self._result(request,PositionLifecycleState.PARTIAL_CLOSE,decision,True,result.broker_response,EventType.POSITION_PARTIAL_CLOSED)
  return await self._result(request,PositionLifecycleState.OPEN,decision,False,result.broker_response)
 async def scale_in(self,request:LifecycleRequest)->LifecycleResult:
  d=scaling.scale_in(request.policy,bool(request.scale_risk_decision and request.scale_risk_decision.approved))
  # Lifecycle owns no entry route: approved scale-in remains a recommendation for a future approved execution request.
  return await self._result(request,PositionLifecycleState.SCALED_IN,d,d.approved,{},EventType.POSITION_SCALED_IN if d.approved else None)
 async def scale_out(self,request:LifecycleRequest)->LifecycleResult:
  d=scaling.scale_out(request.policy,bool(request.scale_risk_decision and request.scale_risk_decision.approved))
  return await self._result(request,PositionLifecycleState.SCALED_OUT,d,d.approved,{},EventType.POSITION_SCALED_OUT if d.approved else None)
 async def _modify(self,r:LifecycleRequest,d:LifecycleDecision,state:PositionLifecycleState,event:EventType)->LifecycleResult:
  if not d.approved:return await self._result(r,PositionLifecycleState.OPEN,d,False,{})
  result=await self._execution.modify(r.position.account_id,r.position.position_id,r.correlation_id,d.target_stop_loss,r.position.take_profit)
  return await self._result(r,state,d,result.status.value=='open',result.broker_response,event)
 async def _result(self,r:LifecycleRequest,state:PositionLifecycleState,d:LifecycleDecision,success:bool,response:dict[str,object],event:EventType|None=None)->LifecycleResult:
  now=datetime.now(UTC);out=LifecycleResult(result_id=new_correlation_id(),timestamp=now,position_id=r.position.position_id,state=state,action=d.action,success=success,explanation=d.explanation,broker_response=response)
  if success:self._states[r.position.position_id]=state
  self._knowledge.upsert_knowledge('position_lifecycle',out.result_id,out.model_dump(mode='json'),now,r.position.account_id,out.result_id)
  self._metrics.increment('lifecycle.actions');self._metrics.increment(f'lifecycle.{d.action}' if d.action!='none' else 'lifecycle.deferred');self._metrics.gauge('lifecycle.latency_ms',0)
  if event:await self._publish(event,r,out)
  await self._publish(EventType.POSITION_LIFECYCLE_UPDATED,r,out)
  return out
 async def _publish(self,event:EventType,r:LifecycleRequest,out:LifecycleResult)->None:
  await self._events.publish(DomainEvent(event_id=new_correlation_id(),event_type=event,occurred_at=out.timestamp,correlation_id=r.correlation_id,account_id=r.position.account_id,payload={'position_id':r.position.position_id,'symbol':r.position.symbol,'state':out.state,'action':out.action,'success':out.success}))
