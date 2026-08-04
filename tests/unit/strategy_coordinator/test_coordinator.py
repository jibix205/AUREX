from datetime import UTC,datetime
from aurex.core.contracts.strategy import TradeProposal
from aurex.strategy_coordinator import StrategyCoordinator
def p(i,d='BUY',c=.5):return TradeProposal(strategy_id=i,symbol='XAUUSDC',direction=d,rationale='x',confidence_hint=c,timestamp=datetime.now(UTC),entry_price=1,stop_loss=.5,take_profit=2,metadata={'confidence_score':str(c*100),'risk_reward':'2','atr':'1','spread':'1'})
def test_ranking_duplicates_conflicts_and_limit():
 r=StrategyCoordinator({'a':1,'b':2},max_per_symbol=1).coordinate([p('a','BUY',.8),p('b','SELL',.7),p('a','BUY',.8)])
 assert len(r.accepted_proposals)==1 and r.accepted_proposals[0].strategy_id=='a' and len(r.rejected_decisions)==2
