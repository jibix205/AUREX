from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class RecoveryStatus(StrEnum): PENDING='pending';RUNNING='running';COMPLETED='completed';FAILED='failed';SKIPPED='skipped'
class RecoveryAction(StrEnum): BROKER_RECONNECT='broker_reconnect';MARKET_DATA_RESTART='market_data_restart';SCHEDULER_RESTART='scheduler_restart';EVENT_BUS_RESTART='event_bus_restart';DATABASE_RECONNECT='database_reconnect';TELEGRAM_RESTART='telegram_restart';NEWS_PROVIDER_REFRESH='news_provider_refresh';HEARTBEAT_RESTORE='heartbeat_restore';POSITION_RECONCILIATION='position_reconciliation';ORDER_RECONCILIATION='order_reconciliation'
class RecoveryRequest(BaseModel): model_config=ConfigDict(frozen=True);request_id:str;correlation_id:str;component:str;reason:str;recommended_action:RecoveryAction;timestamp:datetime
class RecoveryResult(BaseModel): model_config=ConfigDict(frozen=True);recovery_id:str;status:RecoveryStatus;action:RecoveryAction;component:str;started_at:datetime;completed_at:datetime;duration_ms:float=Field(ge=0);success:bool;message:str;retry_count:int=0
class ReconciliationReport(BaseModel): model_config=ConfigDict(frozen=True);timestamp:datetime;account_id:str;missing_positions:tuple[str,...]=();unexpected_positions:tuple[str,...]=();missing_orders:tuple[str,...]=();unexpected_orders:tuple[str,...]=()
