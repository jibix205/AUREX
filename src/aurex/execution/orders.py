"""Order classification helpers."""
from aurex.execution.models import OrderType


def is_pending(order_type: OrderType) -> bool:
    return order_type in {OrderType.BUY_LIMIT, OrderType.SELL_LIMIT, OrderType.BUY_STOP, OrderType.SELL_STOP}
def direction(order_type: OrderType) -> str:
    return "BUY" if order_type in {OrderType.BUY, OrderType.BUY_LIMIT, OrderType.BUY_STOP} else "SELL"
