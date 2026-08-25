import asyncio
from pathlib import Path

from aurex.app import ApplicationBootstrap, RuntimeStatus
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry


class Component:
 def __init__(self):self.calls=[]
 async def initialize(self):self.calls.append('initialize')
 async def start(self):self.calls.append('start')
 async def stop(self):self.calls.append('stop')
def test_runtime_bootstrap_lifecycle_events_and_history(tmp_path:Path):
 async def run():
  db=SQLiteDatabase(tmp_path/'a.db');db.migrate();events=[]
  async def cap(e):events.append(str(e.event_type))
  bus=EventBus();bus.subscribe('*',cap);repo=KnowledgeBaseRepository(db);component=Component();app=ApplicationBootstrap({'health':component},bus,repo,MetricsRegistry())
  started=await app.start();assert started.runtime_status is RuntimeStatus.RUNNING and component.calls==['initialize','start']
  stopped=await app.stop();assert stopped.runtime_status is RuntimeStatus.STOPPED and component.calls[-1]=='stop'
  assert 'runtime.started' in events and 'runtime.snapshot_created' in events and repo.list_knowledge('runtime_history')
 asyncio.run(run())
