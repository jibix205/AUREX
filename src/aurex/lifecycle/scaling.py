from decimal import Decimal

from aurex.execution.models import PositionSnapshot
from aurex.lifecycle.models import LifecycleAction, LifecycleDecision, LifecyclePolicy


def partial(position:PositionSnapshot,percentage:Decimal,done:tuple[Decimal,...])->LifecycleDecision:
 if percentage in done:return LifecycleDecision(action=LifecycleAction.NONE,approved=False,explanation='Partial-close rule already executed.')
 if percentage<=0 or percentage>=100:return LifecycleDecision(action=LifecycleAction.NONE,approved=False,explanation='Partial-close percentage is invalid.')
 return LifecycleDecision(action=LifecycleAction.PARTIAL_CLOSE,approved=True,explanation=f'Partial close of {percentage}% approved.',close_volume=position.volume*percentage/Decimal(100))
def scale_in(policy:LifecyclePolicy,risk_approved:bool)->LifecycleDecision:
 return LifecycleDecision(action=LifecycleAction.SCALE_IN,approved=policy.scale_in_enabled and risk_approved,explanation='Scale-in requires enabled policy and approved RiskDecision.')
def scale_out(policy:LifecyclePolicy,risk_approved:bool)->LifecycleDecision:
 return LifecycleDecision(action=LifecycleAction.SCALE_OUT,approved=policy.scale_out_enabled and risk_approved,explanation='Scale-out requires enabled policy and approved RiskDecision.')
