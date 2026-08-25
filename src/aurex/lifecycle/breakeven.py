from decimal import Decimal

from aurex.execution.models import PositionSnapshot
from aurex.lifecycle.models import LifecycleAction, LifecycleDecision, LifecyclePolicy


def recommend(position:PositionSnapshot,price:Decimal,policy:LifecyclePolicy)->LifecycleDecision:
 buy=position.direction.upper()=='BUY'; profit=(price-position.entry_price) if buy else (position.entry_price-price)
 if policy.break_even_trigger<=0 or profit<policy.break_even_trigger:return LifecycleDecision(action=LifecycleAction.NONE,approved=False,explanation='Break-even trigger not reached.')
 target=position.entry_price+(policy.break_even_lock_in if buy else -policy.break_even_lock_in)
 current=position.stop_loss
 if current is not None and ((buy and target<=current) or (not buy and target>=current)):return LifecycleDecision(action=LifecycleAction.NONE,approved=False,explanation='Break-even would not improve stop loss.')
 return LifecycleDecision(action=LifecycleAction.BREAK_EVEN,approved=True,explanation='Break-even trigger reached; stop improves protection.',target_stop_loss=target)
