import asyncio
from datetime import UTC, datetime

from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.learning import (
 AILearningEngine,
 EvaluationMetrics,
 ModelMetadata,
 ModelVersion,
 TrainingConfiguration,
 TrainingResult,
 TrainingStatus,
)
from aurex.observability import MetricsRegistry


def test_dataset_duplicate_snapshot_and_registry(tmp_path):
 async def run():
  db=SQLiteDatabase(tmp_path/'l.db');db.migrate();events=[]
  async def cap(e):events.append(str(e.event_type))
  bus=EventBus();bus.subscribe('*',cap);engine=AILearningEngine(KnowledgeBaseRepository(db),bus,MetricsRegistry());now=datetime.now(UTC)
  p={'record_id':'r','correlation_id':'c','account_id':'a','strategy_id':'s','symbol':'EURUSD','timeframe':'M5','timestamp':now.isoformat(),'features':{'structure':'bullish','confluence':.8},'labels':{'win':True,'profit':10}}
  assert await engine.collect(p);assert await engine.collect(p) is None;shot=await engine.snapshot('a');assert shot.record_count==1
  meta=ModelMetadata(version=ModelVersion(model_id='m',version='1',registered_at=now),feature_names=('confluence',),label_names=('win',));await engine.register_model(meta)
  cfg=TrainingConfiguration(configuration_id='t',model_id='m',created_at=now,dataset_snapshot_id=shot.snapshot_id);await engine.register_training(cfg,TrainingResult(configuration_id='t',status=TrainingStatus.COMPLETED,timestamp=now,metrics=EvaluationMetrics(accuracy=.8,precision=.7,recall=.6)))
  assert 'dataset.record_created' in events and 'dataset.snapshot_created' in events
 asyncio.run(run())
