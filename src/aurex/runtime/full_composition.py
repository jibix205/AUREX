"""Profile-driven composition of public trading runtime services."""
from dataclasses import dataclass
from aurex.runtime.bootstrap_composition import RuntimeBootstrapComposer
from aurex.runtime.plugins import PluginDiscoveryService,RuntimeStrategyConfiguration
@dataclass(frozen=True)
class TradingRuntimeServices:
 plugin_service:PluginDiscoveryService
 plugins:object
 strategies:object
 coordinator:object
 news_filter:object
 adaptive:object
 ai:object
 risk:object
 execution:object
 context_factory:object
 risk_request_factory:object
 execution_request_factory:object
 scheduler:object
class ProfileDrivenRuntimeComposer:
 def __init__(self,events):self.composer=RuntimeBootstrapComposer(events)
 async def compose(self,profile,services:TradingRuntimeServices):
  # Profile validates strategy enablement before any pipeline job registration.
  return await self.composer.compose(profile,services.plugin_service,services.plugins,services.strategies,services.coordinator,services.news_filter,services.adaptive,services.ai,services.risk,services.execution,services.context_factory,services.risk_request_factory,services.execution_request_factory,services.scheduler)
