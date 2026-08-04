from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel,ConfigDict
class PaperTrade(BaseModel): model_config=ConfigDict(frozen=True);trade_id:str;symbol:str;strategy_id:str;opened_at:datetime;closed_at:datetime|None=None;entry:Decimal;exit:Decimal|None=None;volume:Decimal;profit:Decimal|None=None;rr:Decimal|None=None;outcome:str='open'
class PaperTradingStatistics(BaseModel): model_config=ConfigDict(frozen=True);trades:int=0;wins:int=0;losses:int=0;win_rate:float=0;loss_rate:float=0;profit_factor:float=0;average_rr:float=0;largest_winner:Decimal=Decimal('0');largest_loser:Decimal=Decimal('0');consecutive_wins:int=0;consecutive_losses:int=0;maximum_drawdown:Decimal=Decimal('0');average_holding_seconds:float=0
class PaperTradingReport(BaseModel): model_config=ConfigDict(frozen=True);trades:tuple[PaperTrade,...];statistics:PaperTradingStatistics;by_symbol:dict[str,PaperTradingStatistics];by_strategy:dict[str,PaperTradingStatistics]
