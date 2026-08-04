from datetime import UTC, datetime

import asyncio

from aurex.core.events import DomainEvent
from aurex.intelligence import EventBus


def test_event_bus_delivers_matching_and_wildcard_subscribers() -> None:
    asyncio.run(_delivery_case())


async def _delivery_case() -> None:
    seen: list[str] = []

    async def receive(event: DomainEvent) -> None:
        seen.append(event.event_id)

    bus = EventBus()
    bus.subscribe("market.updated", receive)
    bus.subscribe("*", receive)
    await bus.publish(DomainEvent(event_id="one", event_type="market.updated", occurred_at=datetime.now(UTC), correlation_id="c"))
    assert seen == ["one", "one"]


def test_event_bus_isolates_failing_subscriber() -> None:
    asyncio.run(_failure_case())


async def _failure_case() -> None:
    seen: list[str] = []

    async def fail(_: DomainEvent) -> None:
        raise RuntimeError("expected")

    async def receive(event: DomainEvent) -> None:
        seen.append(event.event_id)

    bus = EventBus()
    bus.subscribe("market.updated", fail)
    bus.subscribe("market.updated", receive)
    await bus.publish(DomainEvent(event_id="one", event_type="market.updated", occurred_at=datetime.now(UTC), correlation_id="c"))
    assert seen == ["one"]
