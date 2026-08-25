"""In-memory normalized position/order lifecycle projection."""
from datetime import datetime
from decimal import Decimal

from aurex.execution.models import ExecutionStatus, OrderSnapshot, PositionSnapshot


class PositionManager:
    def __init__(self) -> None:
        self._positions: dict[str, PositionSnapshot] = {}
        self._orders: dict[str, OrderSnapshot] = {}
        self._history: list[PositionSnapshot] = []

    def add_position(self, value: PositionSnapshot) -> None:
        self._positions[value.position_id] = value

    def add_order(self, value: OrderSnapshot) -> None:
        self._orders[value.order_id] = value

    def update_position(
        self,
        position_id: str,
        *,
        stop_loss: object = None,
        take_profit: object = None,
        updated_at: datetime,
    ) -> PositionSnapshot | None:
        value = self._positions.get(position_id)
        if not value:
            return None
        update: dict[str, object] = {"updated_at": updated_at}
        if stop_loss is not None:
            update["stop_loss"] = stop_loss
        if take_profit is not None:
            update["take_profit"] = take_profit
        updated = value.model_copy(update=update)
        self._positions[position_id] = updated
        return updated

    # kept for lifecycle engine compatibility
    def modify_position(
        self,
        position_id: str,
        stop_loss: object,
        take_profit: object,
        timestamp: datetime,
    ) -> PositionSnapshot | None:
        return self.update_position(
            position_id, stop_loss=stop_loss, take_profit=take_profit, updated_at=timestamp
        )

    def partially_close_position(
        self, position_id: str, closed_volume: Decimal, timestamp: datetime
    ) -> PositionSnapshot | None:
        value = self._positions.get(position_id)
        if not value:
            return None
        remaining = value.volume - closed_volume
        if remaining <= 0:
            return self.close_position(position_id, timestamp)
        updated = value.model_copy(update={"volume": remaining, "updated_at": timestamp, "status": ExecutionStatus.PARTIAL})
        self._positions[position_id] = updated
        return updated

    def close_position(self, position_id: str, timestamp: datetime) -> PositionSnapshot | None:
        value = self._positions.pop(position_id, None)
        if not value:
            return None
        closed = value.model_copy(update={"status": ExecutionStatus.CLOSED, "updated_at": timestamp})
        self._history.append(closed)
        return closed

    def cancel_order(self, order_id: str, timestamp: datetime) -> OrderSnapshot | None:
        value = self._orders.pop(order_id, None)
        return value.model_copy(update={"status": ExecutionStatus.CANCELLED, "updated_at": timestamp}) if value else None

    def positions(
        self,
        account_id: str | None = None,
        symbol: str | None = None,
        strategy_id: str | None = None,
    ) -> tuple[PositionSnapshot, ...]:
        return tuple(
            p for p in self._positions.values()
            if (account_id is None or p.account_id == account_id)
            and (symbol is None or p.symbol == symbol)
            and (strategy_id is None or p.strategy_id == strategy_id)
        )

    def orders(self, account_id: str | None = None) -> tuple[OrderSnapshot, ...]:
        return tuple(o for o in self._orders.values() if account_id is None or o.account_id == account_id)

    def history(self) -> tuple[PositionSnapshot, ...]:
        return tuple(self._history)
