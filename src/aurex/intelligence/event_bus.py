"""Async in-process Intelligence Core event bus with isolated subscribers."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from aurex.core.events import DomainEvent

EventSubscriber = Callable[[DomainEvent], Awaitable[None]]


class EventBus:
    """Dispatch immutable events to subscribers without sharing domain state."""

    def __init__(self, queue_capacity: int = 1000) -> None:
        self._subscribers: dict[str, list[EventSubscriber]] = {}
        self._queue_capacity = queue_capacity
        self._logger = logging.getLogger("aurex.intelligence")

    def subscribe(self, event_type: str, subscriber: EventSubscriber) -> None:
        """Register an async subscriber for an event type or `*` wildcard."""
        self._subscribers.setdefault(event_type, []).append(subscriber)

    async def publish(self, event: DomainEvent) -> None:
        """Publish an event and isolate independent subscriber failures."""
        subscribers = [*self._subscribers.get(event.event_type, []), *self._subscribers.get("*", [])]
        if not subscribers:
            return
        results = await asyncio.gather(*(subscriber(event) for subscriber in subscribers), return_exceptions=True)
        for result in results:
            if isinstance(result, Exception):
                self._logger.exception(
                    "Event subscriber failed for event %s: %s", event.event_id, result,
                    extra={"correlation_id": event.correlation_id},
                )

    @property
    def queue_capacity(self) -> int:
        """Expose configured future queue capacity for observability and validation."""
        return self._queue_capacity
