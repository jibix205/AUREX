"""Broker plugin registry with optional Python package entry-point discovery."""

from collections.abc import Callable
from importlib.metadata import entry_points
from typing import Any

from aurex.core.contracts import BrokerAdapter

BrokerFactory = Callable[..., BrokerAdapter]


class BrokerPluginRegistry:
    """Registers broker factories and discovers installed `aurex.brokers` plugins."""

    def __init__(self) -> None:
        self._factories: dict[str, BrokerFactory] = {}

    def register(self, plugin_id: str, factory: BrokerFactory) -> None:
        """Register a unique broker plugin factory."""
        if not plugin_id or plugin_id in self._factories:
            raise ValueError(f"Broker plugin is invalid or already registered: {plugin_id!r}")
        self._factories[plugin_id] = factory

    def discover(self) -> list[str]:
        """Load installed entry points; each must expose a broker factory."""
        discovered: list[str] = []
        for entry_point in entry_points(group="aurex.brokers"):
            self.register(entry_point.name, entry_point.load())
            discovered.append(entry_point.name)
        return discovered

    def create(self, plugin_id: str, **kwargs: Any) -> BrokerAdapter:
        """Construct a selected broker adapter without exposing registry internals."""
        try:
            return self._factories[plugin_id](**kwargs)
        except KeyError as error:
            raise KeyError(f"Broker plugin is not registered: {plugin_id!r}") from error

    def available(self) -> tuple[str, ...]:
        """Return available plugin IDs in stable order."""
        return tuple(sorted(self._factories))
