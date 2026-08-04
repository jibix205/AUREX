import asyncio
from datetime import UTC,datetime,timedelta
from pathlib import Path
from aurex.infrastructure.database import KnowledgeBaseRepository,SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.news import *
from aurex.observability import MetricsRegistry
class FakeProvider:
 provider_name='fake'
 async def initialize(self):pass
 async def refresh(self):pass
 def health(self):return ProviderHealth.HEALTHY
 def events(self):return [NewsEvent(event_id='n',timestamp=datetime(2026,1,1,12,tzinfo=UTC),country='US',currency='USD',title='CPI',impact=Impact.HIGH,source='fake')]
def test_blackout_mapping_persistence_events(tmp_path:Path):
 async def run():
  db=SQLiteDatabase(tmp_path/'n.db');db.migrate();events=[]
  async def cap(e):events.append(str(e.event_type))
  bus=EventBus();bus.subscribe('*',cap);engine=NewsIntelligenceEngine(FakeProvider(),bus,KnowledgeBaseRepository(db),MetricsRegistry(),NewsPolicy(currency_symbols={'USD':('EURUSD','XAUUSD')}))
  snapshot=engine.snapshot(datetime(2026,1,1,11,45,tzinfo=UTC));assert not snapshot.news_allowed and snapshot.affected_symbols==('EURUSD','XAUUSD')
  # refresh uses current time, validates provider/persistence/event flow deterministically enough
  await engine.refresh('a');assert 'news.updated' in events and 'news.snapshot_created' in events
 asyncio.run(run())
