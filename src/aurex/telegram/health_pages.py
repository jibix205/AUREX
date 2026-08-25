"""Read-only health/recovery public dashboard providers."""
from dataclasses import dataclass


@dataclass(frozen=True)
class HealthDashboardView:
 overall:str;components:tuple[str,...];alerts:tuple[str,...]
@dataclass(frozen=True)
class RecoveryDashboardView:
 recommendations:tuple[str,...];history:tuple[str,...]
class HealthDashboardProvider:
 def __init__(self,snapshot_provider):self.snapshot_provider=snapshot_provider
 async def snapshot(self):
  value=await self.snapshot_provider()
  if value is None:return None
  return HealthDashboardView(str(value.overall_status),tuple(f'{x.component_name}: {x.status}' for x in value.components),tuple(value.active_alerts))
class RecoveryDashboardProvider:
 def __init__(self,recommendations,history):self.recommendations,self.history=recommendations,history
 async def snapshot(self):
  rec=await self.recommendations();hist=await self.history()
  return RecoveryDashboardView(tuple(str(x) for x in rec),tuple(str(x) for x in hist))
