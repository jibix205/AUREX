from datetime import UTC, datetime
from decimal import Decimal

from aurex.execution import ExecutionStatus, PositionManager, PositionSnapshot


def test_position_manager_groups_and_transitions_history() -> None:
 manager=PositionManager(); now=datetime.now(UTC)
 item=PositionSnapshot(position_id='p',account_id='a',symbol='EURUSD',strategy_id='s',direction='BUY',volume=Decimal('.1'),entry_price=Decimal('1.1'),status=ExecutionStatus.OPEN,opened_at=now,updated_at=now)
 manager.add_position(item)
 assert manager.positions(account_id='a',symbol='EURUSD',strategy_id='s') == (item,)
 closed=manager.close_position('p',now)
 assert closed and closed.status is ExecutionStatus.CLOSED and manager.history()==(closed,)
