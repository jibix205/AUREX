"""Bridges validated plugin records into the existing public StrategyRegistry."""
def register_enabled_strategies(plugin_registry, strategy_registry):
 for record in plugin_registry.enabled():
  plugin=record.plugin
  if not hasattr(plugin,'evaluate') or not hasattr(plugin,'strategy_id'):raise TypeError('Enabled plugin is not a StrategyPlugin.')
  strategy_registry.register(plugin)
