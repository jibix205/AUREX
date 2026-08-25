from aurex.orchestration import StrategyRegistry
from aurex.plugins import PluginCompatibilityChecker, PluginLoader, PluginRegistry
from aurex.runtime.composition import RuntimeCompositionService


def test_invalid_profile_composes_monitoring_mode_without_discovery():
 report=RuntimeCompositionService(PluginLoader(),PluginRegistry(PluginCompatibilityChecker()),StrategyRegistry(),None).compose()
 assert report.monitoring_mode and report.loaded_plugins==()
