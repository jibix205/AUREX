"""Builds orchestration context only from injected normalized providers."""
from datetime import UTC, datetime

from aurex.core.contracts.strategy import StrategyContext
from aurex.orchestration import OrchestrationContext


class RuntimeContextProvider:
 def __init__(self,account_provider,policy,symbol,market_provider,structure_provider,profile_name,enabled_symbols,news_allowed=lambda:True,schedule_allowed=lambda:True):self.account_provider,self.policy,self.symbol,self.market_provider,self.structure_provider,self.profile_name,self.enabled_symbols,self.news_allowed,self.schedule_allowed=account_provider,policy,symbol,market_provider,structure_provider,profile_name,enabled_symbols,news_allowed,schedule_allowed
 async def build(self,account_id,timeframe):
  readiness=await self.account_provider.readiness(account_id)
  if not readiness.ready or readiness.snapshot is None:
   raise RuntimeError(f"Account risk state is not ready: {', '.join(readiness.missing_fields)}")
  market=await self.market_provider(self.symbol.canonical_symbol);structure=await self.structure_provider(self.symbol.canonical_symbol,timeframe)
  tick=getattr(market,'spread',0)
  return OrchestrationContext(strategy_context=StrategyContext(evaluation_time=datetime.now(UTC),profile_name=self.profile_name,enabled_symbols=list(self.enabled_symbols)),account=readiness.snapshot,policy=self.policy,market=market,structure=structure,symbol=self.symbol,spread=float(tick),max_acceptable_spread=float(tick) if tick else 0,schedule_allowed=self.schedule_allowed(),news_allowed=self.news_allowed())
