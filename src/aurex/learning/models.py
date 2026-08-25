from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class DatasetFeature(BaseModel): model_config=ConfigDict(frozen=True);name:str;value:float|str|bool|None=None
class DatasetLabel(BaseModel): model_config=ConfigDict(frozen=True);name:str;value:float|str|bool
class DatasetRecord(BaseModel):
 model_config=ConfigDict(frozen=True)
 record_id:str;correlation_id:str;account_id:str;strategy_id:str;symbol:str;timeframe:str;timestamp:datetime;features:tuple[DatasetFeature,...];labels:tuple[DatasetLabel,...];complete:bool=True
class DatasetSnapshot(BaseModel): model_config=ConfigDict(frozen=True);snapshot_id:str;timestamp:datetime;account_id:str;record_count:int;records:tuple[DatasetRecord,...]
class ModelVersion(BaseModel): model_config=ConfigDict(frozen=True);model_id:str;version:str;registered_at:datetime;description:str=''
class ModelMetadata(BaseModel): model_config=ConfigDict(frozen=True);version:ModelVersion;feature_names:tuple[str,...]=();label_names:tuple[str,...]=()
class TrainingStatus(StrEnum): PENDING='pending';COMPLETED='completed';FAILED='failed'
class TrainingConfiguration(BaseModel): model_config=ConfigDict(frozen=True);configuration_id:str;model_id:str;created_at:datetime;dataset_snapshot_id:str;parameters:dict[str,str|float|int|bool]=Field(default_factory=dict)
class EvaluationMetrics(BaseModel): model_config=ConfigDict(frozen=True);accuracy:float=Field(ge=0,le=1);precision:float=Field(ge=0,le=1);recall:float=Field(ge=0,le=1)
class TrainingResult(BaseModel): model_config=ConfigDict(frozen=True);configuration_id:str;status:TrainingStatus;timestamp:datetime;metrics:EvaluationMetrics|None=None;message:str=''
class PredictionRecord(BaseModel): model_config=ConfigDict(frozen=True);timestamp:datetime;model_id:str;input_record_id:str;prediction:float
