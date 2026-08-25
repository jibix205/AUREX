"""Profile-driven public composition of plugins, pipeline, and scheduler."""
from datetime import UTC, datetime

from aurex.core.events import DomainEvent
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.runtime.pipeline_handler import RuntimeTradingPipelineHandler
from aurex.runtime.plugins import RuntimeStrategyConfiguration
from aurex.runtime.trading_pipeline import RuntimeTradingPipeline
from aurex.scheduler import SchedulerJob, SchedulerPriority


class RuntimeBootstrapComposer:
 def __init__(self,events):self.events=events
 async def compose(self,profile,plugin_service,plugins,strategies,coordinator,news_filter,adaptive,ai,risk,execution,context_factory,risk_request_factory,execution_request_factory,scheduler):
  await self._event('runtime.bootstrap.started',{});await self._event('runtime.profile.loaded',{'profile':profile.profile_name})
  config=RuntimeStrategyConfiguration(enabled_strategies=profile.enabled_strategy_plugins,disabled_strategies=profile.disabled_strategies,priority_overrides=profile.strategy_priority_overrides,maximum_enabled_strategies=profile.maximum_enabled_strategies,default_strategy_state=profile.default_strategy_state)
  report=await plugin_service.load(config);await self._event('runtime.plugins.loaded',{'enabled':len(report.enabled),'rejected':len(report.rejected)})
  pipeline=RuntimeTradingPipeline(plugins,coordinator,news_filter,adaptive,ai,risk,execution,context_factory,risk_request_factory,execution_request_factory,self.events)
  await self._event('runtime.pipeline.created',{})
  await scheduler.register(SchedulerJob(job_id='trading_pipeline',job_name='Trading Pipeline',category='strategy_cycle',priority=SchedulerPriority.NORMAL,interval=__import__('datetime').timedelta(seconds=profile.strategy_evaluation_interval)),RuntimeTradingPipelineHandler(pipeline))
  await self._event('runtime.scheduler.ready',{});await self._event('runtime.bootstrap.completed',{})
  return pipeline,report
 async def _event(self,event_type,payload):await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=event_type,occurred_at=datetime.now(UTC),correlation_id=new_correlation_id(),payload=payload))
