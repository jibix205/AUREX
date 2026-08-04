from aurex.infrastructure.broker.registry import BrokerPluginRegistry


def test_registry_registers_and_builds_plugin_factory() -> None:
    registry = BrokerPluginRegistry()
    registry.register("fake", lambda name: {"adapter": name})  # type: ignore[arg-type]
    assert registry.available() == ("fake",)
    assert registry.create("fake", name="test") == {"adapter": "test"}
