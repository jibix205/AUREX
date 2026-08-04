from dataclasses import dataclass
from decimal import Decimal
from pydantic import BaseModel,ConfigDict,Field
from aurex.core.contracts.strategy import TradeProposal
class TradeProposalScore(BaseModel): model_config=ConfigDict(frozen=True);proposal:TradeProposal;score:float=Field(ge=0,le=100);factors:dict[str,float]
class ConflictResolution(BaseModel): model_config=ConfigDict(frozen=True);symbol:str;winner:TradeProposal;rejected:tuple[TradeProposal,...];reason:str
class ProposalRanking(BaseModel): model_config=ConfigDict(frozen=True);scores:tuple[TradeProposalScore,...]
class CoordinatorDecision(BaseModel): model_config=ConfigDict(frozen=True);proposal:TradeProposal;accepted:bool;reason:str
class CoordinatorResult(BaseModel): model_config=ConfigDict(frozen=True);accepted_proposals:tuple[TradeProposal,...];rejected_decisions:tuple[CoordinatorDecision,...];ranking:ProposalRanking;winning_strategies:tuple[str,...];overall_confidence:float
