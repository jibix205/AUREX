"""Broker-independent live market-data gateway contract."""

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from aurex.market.models import Tick


@runtime_checkable
class MarketDataGateway(Protocol):
    """A broker adapter/data provider yields already canonicalized quote candidates."""

    async def latest_ticks(self, symbols: Sequence[str]) -> list[Tick]:
        """Return latest quote candidates for requested canonical symbols."""

    async def reconnect(self) -> None:
        """Restore the data subscription/connection after a recoverable failure."""
