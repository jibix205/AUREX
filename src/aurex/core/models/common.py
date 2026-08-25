"""Common immutable value models."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class Price(BaseModel):
    """A decimal price expressed in the broker/account instrument context."""

    model_config = ConfigDict(frozen=True)
    value: Decimal
    captured_at: datetime
