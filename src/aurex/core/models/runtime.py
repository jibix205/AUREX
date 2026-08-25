"""Runtime context models."""

from datetime import datetime

from pydantic import BaseModel, Field


class RuntimeContext(BaseModel):
    """Traceable identity and operating context for an application run."""

    correlation_id: str = Field(min_length=1)
    started_at: datetime
    environment: str = Field(min_length=1)
    profile: str = Field(min_length=1)
