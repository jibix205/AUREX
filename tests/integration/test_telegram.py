import asyncio
from datetime import UTC, datetime
from pathlib import Path

from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry
from aurex.telegram import *


def test_authorization_routing_events_and_history(tmp_path:Path):
 async def run():
  db=SQLiteDatabase(tmp_path/'t.db');db.migrate();events=[]
  async def cap(e):events.append(str(e.event_type))
  bus=EventBus();bus.subscribe('*',cap);d=CommandDispatcher();d.register('/status',lambda c:TelegramResponse(success=True,message='healthy',data={'state':'ok'}));d.register('/enable_strategy',lambda c:TelegramResponse(success=True,message='enabled'))
  engine=TelegramControlEngine(Authorizer(AuthorizationPolicy(admins=('1',),read_only=('2',))),d,bus,KnowledgeBaseRepository(db),MetricsRegistry())
  admin=TelegramUser(user_id='1');readonly=TelegramUser(user_id='2');unknown=TelegramUser(user_id='3')
  assert (await engine.handle(TelegramCommand(command='/enable_strategy',user=admin,received_at=datetime.now(UTC),correlation_id='a'))).response.success
  assert not (await engine.handle(TelegramCommand(command='/enable_strategy',user=readonly,received_at=datetime.now(UTC),correlation_id='b'))).authorized
  assert (await engine.handle(TelegramCommand(command='/status',user=readonly,received_at=datetime.now(UTC),correlation_id='c'))).response.success
  assert not (await engine.handle(TelegramCommand(command='/status',user=unknown,received_at=datetime.now(UTC),correlation_id='d'))).authorized
  assert 'telegram.command_completed' in events and 'telegram.authorization_failed' in events
 asyncio.run(run())
