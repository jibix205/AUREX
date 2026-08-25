from datetime import datetime

from aurex.core.utilities.identifiers import new_correlation_id
from aurex.learning.models import DatasetFeature, DatasetLabel, DatasetRecord


class DatasetBuilder:
 required=('correlation_id','account_id','strategy_id','symbol','timeframe','timestamp')
 def build(self,payload:dict[str,object])->DatasetRecord|None:
  if any(key not in payload for key in self.required):return None
  features=tuple(DatasetFeature(name=k,value=v) for k,v in sorted(dict(payload.get('features',{})).items()))
  labels=tuple(DatasetLabel(name=k,value=v) for k,v in sorted(dict(payload.get('labels',{})).items()))
  return DatasetRecord(record_id=str(payload.get('record_id') or new_correlation_id()),correlation_id=str(payload['correlation_id']),account_id=str(payload['account_id']),strategy_id=str(payload['strategy_id']),symbol=str(payload['symbol']),timeframe=str(payload['timeframe']),timestamp=datetime.fromisoformat(str(payload['timestamp'])),features=features,labels=labels,complete=bool(features and labels))
