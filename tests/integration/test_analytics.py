import asyncio
from datetime import UTC, datetime
from pathlib import Path

from aurex.analytics import AnalyticsEngine
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry


def test_analytics_reads_history_and_persists_snapshot(tmp_path:Path):
 async def run():
  db=SQLiteDatabase(tmp_path/'a.db');db.migrate();repo=KnowledgeBaseRepository(db);now=datetime.now(UTC)
  for key,p in [('1',10),('2',-5),('3',20)]:repo.upsert_knowledge('execution_history',key,{'trade':{'profit':p,'rr':2,'symbol':'EURUSD','strategy':'s','session':'london','day':'2026-01-01','week':'2026-W01','month':'2026-01','timestamp':now.isoformat()}},now,'a')
  events=[]
  async def cap(e):events.append(str(e.event_type))
  bus=EventBus();bus.subscribe('*',cap);out=await AnalyticsEngine(repo,bus,MetricsRegistry()).snapshot('a')
  assert out.statistics.total_trades==3 and out.statistics.net_profit==25 and out.statistics.win_rate==2/3
  assert 'analytics.snapshot_created' in events and repo.list_knowledge('performance_snapshot','a')
 asyncio.run(run())
