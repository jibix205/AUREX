from aurex.ai_adaptive import *
from aurex.core.contracts.strategy import TradeProposal


def p(id,c=.5):return TradeProposal(strategy_id=id,symbol='XAUUSDC',direction='BUY',rationale='x',confidence_hint=c)
def test_adaptive_bonus_penalty_ranking_and_limit():
 h=AdaptiveHistory(HistoricalStrategySnapshot(performances=(HistoricalStrategyPerformance(strategy_id='win',total_proposals=30,profitability_score=.8,winning_streak=3),HistoricalStrategyPerformance(strategy_id='loss',total_proposals=30,profitability_score=.2,losing_streak=3))))
 r=AdaptiveEngine(h,AdaptiveConfiguration(minimum_confidence=.3,maximum_simultaneous_accepted_proposals=1)).evaluate((p('loss'),p('win')));assert r.accepted_proposals[0].strategy_id=='win' and len(r.rejected_decisions)==1
def test_performance_service_refreshes_history_before_evaluation():
 class Service:
  def historical_snapshot(self):return HistoricalStrategySnapshot(performances=(HistoricalStrategyPerformance(strategy_id='p',total_proposals=30,profitability_score=.9,winning_streak=2),))
 engine=AdaptiveEngine(AdaptiveHistory(),AdaptiveConfiguration(minimum_confidence=.1),Service());r=engine.evaluate((p('p',.5),));assert r.scores[0].adjustment>0
