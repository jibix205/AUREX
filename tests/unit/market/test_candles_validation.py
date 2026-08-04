from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from aurex.market.candles import CandleManager
from aurex.market.models import Tick, Timeframe
from aurex.market.validation import TickValidator


def tick(at: datetime, bid: str = "100", ask: str = "101") -> Tick:
    return Tick(symbol="XAUUSD", timestamp=at, bid=Decimal(bid), ask=Decimal(ask), volume=Decimal("1"))


def test_rejects_duplicate_and_out_of_order_ticks() -> None:
    validator = TickValidator()
    initial = tick(datetime(2026, 1, 1, tzinfo=UTC))
    assert validator.validate(initial, None) is None
    assert validator.validate(initial, initial) == "duplicate_tick"
    assert validator.validate(tick(initial.timestamp - timedelta(seconds=1)), initial) == "out_of_order_timestamp"


def test_tick_model_rejects_negative_spread() -> None:
    with pytest.raises(ValueError):
        tick(datetime(2026, 1, 1, tzinfo=UTC), "101", "100")


def test_candle_manager_completes_previous_bar_and_accumulates_volume() -> None:
    manager = CandleManager((Timeframe.M1,))
    first = tick(datetime(2026, 1, 1, 0, 0, 10, tzinfo=UTC), "100", "102")
    assert manager.ingest(first) == []
    manager.ingest(tick(datetime(2026, 1, 1, 0, 0, 40, tzinfo=UTC), "103", "105"))
    completed = manager.ingest(tick(datetime(2026, 1, 1, 0, 1, 0, tzinfo=UTC), "104", "106"))
    assert len(completed) == 1
    assert completed[0].open == Decimal("101")
    assert completed[0].high == Decimal("104")
    assert completed[0].volume == Decimal("2")
