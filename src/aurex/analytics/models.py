from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel,ConfigDict,Field
class TradeStatistics(BaseModel):
 model_config=ConfigDict(frozen=True)
 total_trades:int=0;wins:int=0;losses:int=0;win_rate:float=0;loss_rate:float=0;gross_profit:Decimal=Decimal('0');gross_loss:Decimal=Decimal('0');net_profit:Decimal=Decimal('0');profit_factor:float=0;expectancy:Decimal=Decimal('0');average_rr:float=0;largest_win:Decimal=Decimal('0');largest_loss:Decimal=Decimal('0');consecutive_wins:int=0;consecutive_losses:int=0;maximum_drawdown:Decimal=Decimal('0');current_drawdown:Decimal=Decimal('0')
class EquityCurveSnapshot(BaseModel): model_config=ConfigDict(frozen=True);timestamp:datetime;equity:Decimal;drawdown:Decimal
class PerformanceSnapshot(BaseModel):
 model_config=ConfigDict(frozen=True)
 timestamp:datetime;account_id:str;statistics:TradeStatistics;daily:dict[str,TradeStatistics]=Field(default_factory=dict);weekly:dict[str,TradeStatistics]=Field(default_factory=dict);monthly:dict[str,TradeStatistics]=Field(default_factory=dict);by_symbol:dict[str,TradeStatistics]=Field(default_factory=dict);by_strategy:dict[str,TradeStatistics]=Field(default_factory=dict);by_session:dict[str,TradeStatistics]=Field(default_factory=dict);equity_curve:tuple[EquityCurveSnapshot,...]=()
