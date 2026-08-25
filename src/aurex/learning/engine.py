from datetime import UTC, datetime

from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.learning.dataset import DatasetBuilder
from aurex.learning.models import *
from aurex.learning.registry import LearningRegistry
from aurex.observability import MetricsRegistry


class AILearningEngine:
 def __init__(self,knowledge:KnowledgeBaseRepository,events:EventBus,metrics:MetricsRegistry,registry:LearningRegistry|None=None):self.knowledge,self.events,self.metrics,self.registry=knowledge,events,metrics,registry or LearningRegistry();self._seen=set();self._records=[]
 async def collect(self,payload:dict[str,object])->DatasetRecord|None:
  record=DatasetBuilder().build(payload)
  if not record or not record.complete:self.metrics.increment('dataset.validation_failures');await self._event(EventType.DATASET_RECORD_REJECTED,{},'invalid');return None
  if record.record_id in self._seen:self.metrics.increment('dataset.duplicates');return None
  self._seen.add(record.record_id);self._records.append(record);self.knowledge.upsert_knowledge('ai_dataset',record.record_id,record.model_dump(mode='json'),record.timestamp,record.account_id,record.correlation_id);self.metrics.increment('dataset.records');await self._event(EventType.DATASET_RECORD_CREATED,record.model_dump(mode='json'),record.account_id);return record
 async def snapshot(self,account_id:str)->DatasetSnapshot:
  records=tuple(x for x in self._records if x.account_id==account_id);out=DatasetSnapshot(snapshot_id=new_correlation_id(),timestamp=datetime.now(UTC),account_id=account_id,record_count=len(records),records=records);self.knowledge.upsert_knowledge('ai_dataset',out.snapshot_id,out.model_dump(mode='json'),out.timestamp,account_id);self.metrics.increment('dataset.snapshots');await self._event(EventType.DATASET_SNAPSHOT_CREATED,{'snapshot_id':out.snapshot_id},account_id);return out
 async def register_model(self,metadata:ModelMetadata)->None:self.registry.register_model(metadata);self.knowledge.upsert_knowledge('model_registry',f'{metadata.version.model_id}:{metadata.version.version}',metadata.model_dump(mode='json'),metadata.version.registered_at);self.metrics.increment('model.versions');await self._event(EventType.MODEL_REGISTERED,{},None)
 async def register_training(self,configuration:TrainingConfiguration,result:TrainingResult)->None:self.registry.register_training(configuration);self.knowledge.upsert_knowledge('training_history',configuration.configuration_id,{'configuration':configuration.model_dump(mode='json'),'result':result.model_dump(mode='json')},result.timestamp);self.metrics.increment('training.requests');self.metrics.increment('training.completed' if result.status is TrainingStatus.COMPLETED else 'training.failed');
 async def _event(self,kind,payload,account):await self.events.publish(DomainEvent(event_id=new_correlation_id(),event_type=kind,occurred_at=datetime.now(UTC),correlation_id=new_correlation_id(),account_id=account,payload=payload))
