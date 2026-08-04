from datetime import datetime,timedelta
from enum import StrEnum
from pydantic import BaseModel,ConfigDict,Field
from aurex.core.contracts.strategy import TradeProposal
class NewsPriority(StrEnum): LOW='low';MEDIUM='medium';HIGH='high';CRITICAL='critical'
class NewsCategory(StrEnum): INTEREST_RATES='interest_rates';CPI='cpi';PPI='ppi';NFP='nfp';GDP='gdp';FOMC='fomc';CENTRAL_BANK_SPEECH='central_bank_speech';EMPLOYMENT='employment';INFLATION='inflation';RETAIL_SALES='retail_sales';PMI='pmi';MANUFACTURING='manufacturing';SERVICES='services';OTHER='other'
class NewsEvent(BaseModel): model_config=ConfigDict(frozen=True);event_id:str;timestamp:datetime;currency:str;priority:NewsPriority;category:NewsCategory;title:str
class NewsFilterConfiguration(BaseModel): model_config=ConfigDict(frozen=True);blackout_before:timedelta=timedelta(minutes=30);blackout_after:timedelta=timedelta(minutes=30);minimum_priority:NewsPriority=NewsPriority.HIGH;enabled_currencies:tuple[str,...]=('USD',);enabled_categories:tuple[NewsCategory,...]=();enable_btc_filtering:bool=False;enable_xau_filtering:bool=True
class NewsDecision(BaseModel): model_config=ConfigDict(frozen=True);proposal:TradeProposal;accepted:bool;reason:str;blocking_event:NewsEvent|None=None;time_remaining_seconds:float|None=None
class NewsFilterResult(BaseModel): model_config=ConfigDict(frozen=True);accepted_proposals:tuple[TradeProposal,...];rejected_decisions:tuple[NewsDecision,...]
