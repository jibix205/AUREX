"""Final runtime composition gate using existing public services only."""
from dataclasses import dataclass

from aurex.plugins import PluginLoader, PluginRegistry, register_enabled_strategies
from aurex.runtime.profile import RuntimeProfileConfiguration


@dataclass(frozen=True)
class RuntimeCompositionReport:
    monitoring_mode: bool
    reasons: tuple[str, ...]
    loaded_plugins: tuple[str, ...]

class RuntimeCompositionService:
    """Discovers validated plugins and registers only profile-enabled strategies."""
    def __init__(self, loader: PluginLoader, plugins: PluginRegistry, strategies, profile: RuntimeProfileConfiguration | None):
        self.loader, self.plugins, self.strategies, self.profile = loader, plugins, strategies, profile

    def compose(self) -> RuntimeCompositionReport:
        if self.profile is None:
            return RuntimeCompositionReport(True, ("Runtime profile is invalid or unavailable.",), ())
        loaded=[]
        for plugin in self.loader.discover():
            self.plugins.register(plugin, enabled=plugin.manifest.plugin_id in self.profile.enabled_strategy_plugins)
            loaded.append(plugin.manifest.plugin_id)
        if not self.plugins.enabled():
            return RuntimeCompositionReport(True, ("No configured compatible strategy plugins are enabled.",), tuple(loaded))
        register_enabled_strategies(self.plugins, self.strategies)
        return RuntimeCompositionReport(False, (), tuple(loaded))
