import asyncio
from datetime import UTC, datetime
from pathlib import Path

from aurex.core.events import DomainEvent
from aurex.infrastructure.database import (
    KnowledgeBaseRepository,
    KnowledgeProjection,
    SQLiteDatabase,
)
from aurex.intelligence import EventBus


def test_event_is_audited_and_queryable_as_operational_knowledge(tmp_path: Path) -> None:
    asyncio.run(_knowledge_case(tmp_path))


async def _knowledge_case(tmp_path: Path) -> None:
    database = SQLiteDatabase(tmp_path / "aurex.db")
    database.migrate()
    repository = KnowledgeBaseRepository(database)
    bus = EventBus()
    bus.subscribe("*", KnowledgeProjection(repository).handle)
    event = DomainEvent(
        event_id="broker-1", event_type="broker.connected", occurred_at=datetime.now(UTC),
        correlation_id="run-1", account_id="demo-a", payload={"server": "Broker-Demo"},
    )
    await bus.publish(event)
    assert repository.get_knowledge("event_summary", "broker-1", "demo-a") == {
        "event_type": "broker.connected", "server": "Broker-Demo"
    }
