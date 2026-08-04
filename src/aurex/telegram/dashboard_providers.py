"""Adapters exposing public service snapshots to OperatorDashboardService."""
class CallableDashboardProvider:
 def __init__(self,callback):self.callback=callback
 async def snapshot(self):
  value=self.callback()
  if hasattr(value,'__await__'):value=await value
  return value
class StrategyDashboardProvider:
 def __init__(self,catalog):self.catalog=catalog
 async def snapshot(self):return {'installed':len(self.catalog.installed()),'enabled':len([x for x in self.catalog.installed() if x.enabled])}
class SymbolDashboardProvider:
 def __init__(self,service):self.service=service
 async def snapshot(self):return {'symbols':len(self.service.available()),'enabled':len(self.service.profile_editor.current_profile.enabled_symbols)}
class RiskDashboardProvider:
 def __init__(self,editor):self.editor=editor
 async def snapshot(self):return self.editor.view()
