from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.market.models import Candle, Timeframe


@pytest.fixture
def knowledge(tmp_path):
    database = SQLiteDatabase(tmp_path / "aic.db")
    database.migrate()
    return KnowledgeBaseRepository(database)


@pytest.fixture
def candles():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    values = []
    price = Decimal(2000)
    for index in range(220):
        movement = Decimal("1.2") if index % 5 else Decimal("-0.45")
        opened = price
        closed = price + movement
        values.append(
            Candle(
                symbol="XAUUSDC",
                timeframe=Timeframe.M5,
                open_time=start + timedelta(minutes=5 * index),
                open=opened,
                high=max(opened, closed) + Decimal("0.35"),
                low=min(opened, closed) - Decimal("0.35"),
                close=closed,
                volume=Decimal(100 + index),
            )
        )
        price = closed
    return tuple(values)
