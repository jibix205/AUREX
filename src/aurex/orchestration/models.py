from datetime import datetime

from pydantic import BaseModel, ConfigDict

from aurex.core.contracts.strategy import StrategyContext
from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.market.models import MarketIntelligenceSnapshot
from aurex.risk.models import AccountRiskSnapshot, RiskPolicy
from aurex.structure.models import StructureState


class OrchestrationContext(BaseModel):
 model_config=ConfigDict(arbitrary_types_allowed=True)
 strategy_context:StrategyContext; account:AccountRiskSnapshot; policy:RiskPolicy; market:MarketIntelligenceSnapshot; structure:StructureState|None=None; symbol:SymbolCapabilities; spread:float=0; max_acceptable_spread:float=0; schedule_allowed:bool=True; news_allowed:bool=True
class OrchestrationRecord(BaseModel):
 model_config=ConfigDict(frozen=True)
 timestamp:datetime; strategy_id:str; status:str; correlation_id:str; explanation:str
