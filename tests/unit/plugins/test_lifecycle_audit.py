import asyncio
from pathlib import Path

from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry
from aurex.plugins import PluginCompatibilityChecker, PluginManifest, PluginRegistry
from aurex.plugins.lifecycle import PluginLifecycleManager


class Plugin:
    strategy_id = "p"
    manifest = PluginManifest(plugin_id="p", name="P", version="1", compatible_runtime_versions=("1.0.0",))

    async def initialize(self, configuration): return None
    async def evaluate(self, context): return []
    async def shutdown(self): return None


def test_plugin_lifecycle_audit_metrics_and_events(tmp_path: Path):
    async def run():
        db = SQLiteDatabase(tmp_path / "plugins.db")
        db.migrate()
        events = EventBus()
        seen = []
        events.subscribe("*", lambda event: asyncio.sleep(0, result=seen.append(event.event_type)))
        metrics = MetricsRegistry()
        knowledge = KnowledgeBaseRepository(db)
        manager = PluginLifecycleManager(
            PluginRegistry(PluginCompatibilityChecker()),
            events,
            metrics,
            knowledge,
        )
        await manager.install_async(Plugin())
        await manager.activate_async("p")
        await manager.reload_async("p")
        await manager.deactivate_async("p")
        assert "plugin.lifecycle.installed" in seen
        assert metrics.snapshot()["plugin.lifecycle.enabled"] == 1
        assert knowledge.list_knowledge("plugin_lifecycle")
        assert manager.audit_history()

    asyncio.run(run())
