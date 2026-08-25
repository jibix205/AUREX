from decimal import Decimal

from aurex.execution.models import PositionSnapshot
from aurex.lifecycle.models import LifecycleAction, LifecycleDecision, LifecyclePolicy


def recommend(position:PositionSnapshot,price:Decimal,policy:LifecyclePolicy)->LifecycleDecision:
 if not policy.trailing_distance or policy.trailing_distance<=0:return LifecycleDecision(action=LifecycleAction.NONE,approved=False,explanation='Trailing policy is disabled.')
 buy=position.direction.upper()=='BUY'; target=price-policy.trailing_distance if buy else price+policy.trailing_distance; current=position.stop_loss
 if current is not None and ((buy and target<=current) or (not buy and target>=current)):return LifecycleDecision(action=LifecycleAction.NONE,approved=False,explanation='Trailing stop would move backward.')
 return LifecycleDecision(action=LifecycleAction.TRAIL,approved=True,explanation='Trailing stop improves protection.',target_stop_loss=target)
