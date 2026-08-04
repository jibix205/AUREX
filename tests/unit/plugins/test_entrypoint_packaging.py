import asyncio

import pytest

from aurex.plugins import PluginCompatibilityChecker, PluginLoader, PluginRegistry
from aurex.runtime.plugins import PluginDiscoveryService, RuntimeStrategyConfiguration
from aurex.orchestration import StrategyRegistry


def test_packaged_strategy_entry_points_construct_and_order():
    plugins = PluginLoader().discover()
    ids = tuple(plugin.manifest.plugin_id for plugin in plugins)
    assert "gold_trend" in ids
    assert "btc_momentum" in ids
    assert ids == tuple(
        plugin.manifest.plugin_id
        for plugin in sorted(plugins, key=lambda plugin: (getattr(plugin, "priority", 100), plugin.manifest.plugin_id))
    )


def test_entrypoint_profile_enablement_and_duplicate_rejection():
    async def run():
        plugins = PluginLoader().discover()
        selected = tuple(plugin.manifest.plugin_id for plugin in plugins[:2])
        strategy_registry = StrategyRegistry()
        report = await PluginDiscoveryService(
            PluginLoader(),
            PluginRegistry(PluginCompatibilityChecker()),
            strategy_registry,
        ).load(RuntimeStrategyConfiguration(enabled_strategies=selected))
        assert report.enabled == selected
        assert tuple(strategy.strategy_id for strategy in strategy_registry.enabled()) == selected

        registry = PluginRegistry(PluginCompatibilityChecker())
        registry.register(plugins[0])
        with pytest.raises(ValueError):
            registry.register(plugins[0])

    asyncio.run(run())
