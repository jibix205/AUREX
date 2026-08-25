from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from aurex.ai_adaptive.models import HistoricalStrategyPerformance
from aurex.paper_validation import PaperTrade


class TradeOutcome(BaseModel):
 model_config=ConfigDict(frozen=True)
 trade:PaperTrade;execution_mode:str;timeframe:str;confidence:float=0;spread:Decimal=Decimal(0);atr:Decimal=Decimal(0);session:str='unknown';execution_latency_ms:float=0
class StrategyPerformanceSnapshot(BaseModel):
 model_config=ConfigDict(frozen=True)
 strategy_id:str;symbol:str|None;execution_mode:str|None;timeframe:str|None;performance:HistoricalStrategyPerformance;generated_at:datetime
