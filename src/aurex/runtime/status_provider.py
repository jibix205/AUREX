"""Read-only dashboard DTO built only from injected public providers."""
from dataclasses import dataclass


@dataclass(frozen=True)
class RuntimeStatusView:
 connection:bool;broker:str|None;account:str|None;mode:str|None;enabled_strategies:tuple[str,...];enabled_symbols:tuple[str,...];scheduler_status:str;health_status:str;last_error:str|None=None
class RuntimeStatusProvider:
 def __init__(self,broker,strategies,scheduler,health_provider=lambda:None):self.broker,self.strategies,self.scheduler,self.health_provider=broker,strategies,scheduler,health_provider
 async def snapshot(self,profile=None):
  report=await self.broker.inspect_capabilities() if self.broker.is_connected else None
  return RuntimeStatusView(self.broker.is_connected,report.broker_name if report else None,report.account.account_number if report else None,profile.runtime_mode if profile else None,tuple(x.strategy_id for x in self.strategies.enabled()),tuple(profile.enabled_symbols) if profile else (),str(getattr(self.scheduler,'_state','unknown')),str(self.health_provider()))
