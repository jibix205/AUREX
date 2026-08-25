"""Coordinates strategies through AI, risk, and execution without analysis or broker access."""
from datetime import UTC, datetime
from decimal import Decimal
from time import perf_counter

from aurex.ai import DeterministicAIDecisionEngine
from aurex.core.contracts.strategy import TradeProposal
from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.execution import ExecutionRequest, OrderType, UniversalExecutionEngine
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry
from aurex.orchestration.models import OrchestrationContext
from aurex.orchestration.registry import StrategyRegistry
from aurex.risk import InstitutionalRiskEngine, RiskRequest


class StrategyOrchestrationEngine:
 def __init__(self,registry:StrategyRegistry,ai:DeterministicAIDecisionEngine,risk:InstitutionalRiskEngine,execution:UniversalExecutionEngine,events:EventBus,knowledge:KnowledgeBaseRepository,metrics:MetricsRegistry)->None:self.registry,self.ai,self.risk,self.execution,self.events,self.knowledge,self.metrics=registry,ai,risk,execution,events,knowledge,metrics;self._seen:set[tuple[str,str,str]] = set()
 async def run(self,ctx:OrchestrationContext)->list[str]:
  started=perf_counter(); outcomes=[];await self._event(EventType.ORCHESTRATION_STARTED,ctx,'system',{})
  self.metrics.increment('orchestration.cycles');self.metrics.gauge('strategy.enabled_count',len(self.registry.enabled()));self.metrics.gauge('strategy.disabled_count',len(self.registry.all())-len(self.registry.enabled()))
  for strategy in self.registry.enabled():
   try:
    proposals=await strategy.evaluate(ctx.strategy_context);self.metrics.increment('strategy.execution_time');await self._event(EventType.STRATEGY_EVALUATED,ctx,strategy.strategy_id,{})
    for proposal in proposals:
     key=(proposal.strategy_id,proposal.symbol,proposal.direction)
     if key in self._seen:await self._event(EventType.STRATEGY_PROPOSAL_REJECTED,ctx,strategy.strategy_id,{'reason':'duplicate'});self.metrics.increment('proposal.rejected');continue
     self._seen.add(key);self.metrics.increment('proposal.count');await self._event(EventType.STRATEGY_PROPOSAL_CREATED,ctx,strategy.strategy_id,{})
     outcomes.append(await self._pipeline(proposal,ctx))
   except Exception as error:outcomes.append('strategy_failure');await self._event(EventType.ORCHESTRATION_FAILED,ctx,strategy.strategy_id,{'error':str(error)})
  self.metrics.gauge('orchestration.duration_ms',(perf_counter()-started)*1000);await self._event(EventType.ORCHESTRATION_COMPLETED,ctx,'system',{'outcomes':outcomes});return outcomes
 async def _pipeline(self,p:TradeProposal,ctx:OrchestrationContext)->str:
  corr=p.correlation_id or new_correlation_id();await self._event(EventType.STRATEGY_PIPELINE_STARTED,ctx,p.strategy_id,{'correlation_id':corr})
  if p.entry_price is None or p.stop_loss is None or p.take_profit is None or p.timeframe is None:return await self._fail(ctx,p,'proposal_missing_execution_fields')
  ai=await self.ai.evaluate(p,{'structure':ctx.structure,'market':ctx.market,'spread':Decimal(str(ctx.spread)),'max_acceptable_spread':Decimal(str(ctx.max_acceptable_spread)),'account_id':ctx.account.account_id,'correlation_id':corr,'timeframe':p.timeframe})
  self.metrics.increment('pipeline.ai')
  if not ai.accepted:return await self._fail(ctx,p,'ai_rejected')
  from aurex.market.models import Timeframe
  risk=await self.risk.evaluate(RiskRequest(proposal=p,timeframe=Timeframe(p.timeframe),entry_price=Decimal(str(p.entry_price)),stop_loss=Decimal(str(p.stop_loss)),take_profit=Decimal(str(p.take_profit)),ai_decision=ai,structure=ctx.structure,market=ctx.market,symbol=ctx.symbol,spread=Decimal(str(ctx.spread)),news_allowed=ctx.news_allowed,schedule_allowed=ctx.schedule_allowed),ctx.account,ctx.policy,corr)
  self.metrics.increment('pipeline.risk')
  if not risk.approved:return await self._fail(ctx,p,'risk_rejected')
  result=await self.execution.execute(ExecutionRequest(request_id=new_correlation_id(),account_id=ctx.account.account_id,proposal=p,ai_decision=ai,risk_decision=risk,symbol=ctx.symbol,market=ctx.market,order_type=OrderType.BUY if p.direction.upper()=='BUY' else OrderType.SELL,correlation_id=corr))
  self.metrics.increment('pipeline.execution')
  state='execution_completed' if result.status.value in {'open','pending'} else 'execution_failed';await self._persist(ctx,p,corr,state,result.explanation);await self._event(EventType.STRATEGY_PIPELINE_COMPLETED if state=='execution_completed' else EventType.STRATEGY_PIPELINE_FAILED,ctx,p.strategy_id,{'result':state});return state
 async def _fail(self,ctx,p,reason):await self._persist(ctx,p,p.correlation_id or '',reason,reason);await self._event(EventType.STRATEGY_PIPELINE_FAILED,ctx,p.strategy_id,{'reason':reason});return reason
 async def _persist(self,ctx,p,corr,status,explanation):self.knowledge.upsert_knowledge('strategy_orchestration',new_correlation_id(),{'strategy_id':p.strategy_id,'proposal':p.model_dump(mode='json'),'correlation_id':corr,'status':status,'explanation':explanation},datetime.now(UTC),ctx.account.account_id)
 async def _event(self,kind,ctx,strategy_id,payload):await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=kind,occurred_at=datetime.now(UTC),correlation_id=new_correlation_id(),account_id=ctx.account.account_id,payload={'strategy_id':strategy_id,**payload}))
