"""Immutable, versioned event primitives for the Intelligence Core."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DomainEvent(BaseModel):
    """An immutable event with audit, account, and causal context."""

    model_config = ConfigDict(frozen=True)

    event_id: str = Field(min_length=1)
    event_type: str = Field(min_length=1)
    occurred_at: datetime
    correlation_id: str = Field(min_length=1)
    causation_id: str | None = None
    account_id: str | None = None
    version: int = Field(default=1, ge=1)
    payload: dict[str, Any] = Field(default_factory=dict)
