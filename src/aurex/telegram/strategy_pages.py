"""Read-only strategy catalog rendering plus public lifecycle actions."""
class StrategyCatalogPageService:
 def __init__(self,catalog,lifecycle=None):self.catalog,self.lifecycle=catalog,lifecycle
 async def snapshot(self):
  return tuple(self.catalog.installed())
 async def render(self):
  entries=[]
  for item in self.catalog.installed():
   entries.append(f'{item.name}\nID: {item.strategy_id}\nVersion: {item.version}\nPriority: {item.priority}\nStatus: {"Enabled" if item.enabled else "Disabled"}\nSymbols: {", ".join(item.symbols) or "Not declared"}\nTimeframes: {", ".join(item.timeframes) or "Not declared"}\n{item.description}')
  return '\n\n'.join(entries) or 'No installed strategy plugins.'
 def enable(self,plugin_id):self.catalog.enable(plugin_id)
 def disable(self,plugin_id):self.catalog.disable(plugin_id)
 def reload(self,plugin_id):
  if self.lifecycle is None:raise RuntimeError('Plugin lifecycle manager is not configured.')
  self.lifecycle.reload(plugin_id)
