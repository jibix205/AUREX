import asyncio
from pathlib import Path

from aurex.health import HealthStatus, SystemHealthMonitor
from aurex.health.checks import static_check
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry


def test_health_snapshot_events_persistence_and_heartbeat(tmp_path:Path):
 async def run():
  db=SQLiteDatabase(tmp_path/'h.db');db.migrate();events=[]
  async def cap(e):events.append(str(e.event_type))
  bus=EventBus();bus.subscribe('*',cap);repo=KnowledgeBaseRepository(db);m=SystemHealthMonitor((static_check('database','Database'),static_check('broker','Broker',HealthStatus.WARNING,'slow')),bus,repo,MetricsRegistry())
  out=await m.run('a');assert out.overall_status is HealthStatus.WARNING and repo.list_knowledge('health_snapshot','a')
  await m.heartbeat('a');assert 'health.recovery_recommended' in events and 'heartbeat.started' in events
 asyncio.run(run())
