from pydantic import BaseModel,ConfigDict,Field
from aurex.core.contracts.strategy import TradeProposal
class HistoricalStrategyPerformance(BaseModel): model_config=ConfigDict(frozen=True);strategy_id:str;total_proposals:int=0;accepted_proposals:int=0;rejected_proposals:int=0;winning_trades:int=0;losing_trades:int=0;win_rate:float=0;average_reward_risk:float=0;average_holding_time:float=0;average_confidence:float=0;maximum_drawdown:float=0;profitability_score:float=0;winning_streak:int=0;losing_streak:int=0
class HistoricalStrategySnapshot(BaseModel): model_config=ConfigDict(frozen=True);performances:tuple[HistoricalStrategyPerformance,...]=()
class AdaptiveConfiguration(BaseModel): model_config=ConfigDict(frozen=True);minimum_confidence:float=0.4;minimum_historical_sample_size:int=20;maximum_confidence_adjustment:float=.25;winning_streak_bonus:float=.05;losing_streak_penalty:float=.05;maximum_simultaneous_accepted_proposals:int=2
class AdaptiveScore(BaseModel): model_config=ConfigDict(frozen=True);proposal:TradeProposal;base_confidence:float;adjustment:float;score:float;reasoning:tuple[str,...]
class AdaptiveDecision(BaseModel): model_config=ConfigDict(frozen=True);score:AdaptiveScore;accepted:bool;reason:str
class AdaptiveResult(BaseModel): model_config=ConfigDict(frozen=True);accepted_proposals:tuple[TradeProposal,...];rejected_decisions:tuple[AdaptiveDecision,...];scores:tuple[AdaptiveScore,...];winning_strategy_ranking:tuple[str,...]
