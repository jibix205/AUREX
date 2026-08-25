"""Pure lifecycle monitor producing recommendations only."""
from aurex.lifecycle import breakeven, trailing
from aurex.lifecycle.models import LifecycleDecision, LifecycleRequest


class LifecycleMonitor:
 def evaluate(self,request:LifecycleRequest)->LifecycleDecision:
  if request.policy.require_healthy_market and not request.market.market_available:return LifecycleDecision(action='none',approved=False,explanation='Market is unavailable; lifecycle action deferred.')
  if request.policy.require_open_session and not (request.market.session_open or request.market.continuous_market):return LifecycleDecision(action='none',approved=False,explanation='Session is closed; lifecycle action deferred.')
  be=breakeven.recommend(request.position,request.current_price,request.policy)
  return be if be.approved else trailing.recommend(request.position,request.current_price,request.policy)
