from datetime import UTC,datetime
from decimal import Decimal
from aurex.execution import ExecutionStatus,PositionSnapshot
from aurex.lifecycle.breakeven import recommend as breakeven
from aurex.lifecycle.trailing import recommend as trailing
from aurex.lifecycle.scaling import partial
from aurex.lifecycle.models import LifecyclePolicy

def position(stop='1.0')->PositionSnapshot:
 now=datetime.now(UTC);return PositionSnapshot(position_id='p',account_id='a',symbol='EURUSD',strategy_id='s',direction='BUY',volume=Decimal('1'),entry_price=Decimal('1.1'),stop_loss=Decimal(stop),status=ExecutionStatus.OPEN,opened_at=now,updated_at=now)
def test_break_even_and_duplicate_prevention():
 policy=LifecyclePolicy(break_even_trigger=Decimal('.01'),break_even_lock_in=Decimal('.001'))
 assert breakeven(position(),Decimal('1.12'),policy).approved
 assert not breakeven(position('1.102'),Decimal('1.12'),policy).approved
def test_trailing_only_improves_stop_and_partial_blocks_duplicate():
 assert trailing(position(),Decimal('1.2'),LifecyclePolicy(trailing_distance=Decimal('.02'))).approved
 assert not trailing(position('1.19'),Decimal('1.2'),LifecyclePolicy(trailing_distance=Decimal('.02'))).approved
 assert partial(position(),Decimal('50'),()).approved
 assert not partial(position(),Decimal('50'),(Decimal('50'),)).approved
