"""Validated configuration models. Loading mechanics live beside these models."""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from aurex.core.enums import OperatingMode


class AccountConfiguration(BaseModel):
    """Account-scoped configuration; future runtimes never share this state."""

    model_config = ConfigDict(extra="forbid")

    account_id: str = Field(min_length=1)
    broker_plugin: str = Field(min_length=1)
    enabled: bool = True
    profile: str | None = None
    symbols: list[str] = Field(default_factory=list)
    strategy_ids: list[str] = Field(default_factory=list)


class ProfileConfiguration(BaseModel):
    """A named, code-free configuration overlay."""

    model_config = ConfigDict(extra="forbid")

    profile_name: str = Field(min_length=1)
    description: str = ""
    mode: OperatingMode
    enabled: bool = True
    overrides: dict[str, Any] = Field(default_factory=dict)


class FeatureFlags(BaseModel):
    """Feature availability policy; later profiles/accounts may overlay these flags."""

    model_config = ConfigDict(extra="forbid")

    ai_engine: bool = True
    news_filter: bool = True
    telegram: bool = True
    multi_account: bool = True
    backtesting: bool = True
    replay: bool = True
    optimization: bool = True
    strategy_plugins: bool = True
    broker_plugins: bool = True
    risk_plugins: bool = True


class EventSettings(BaseModel):
    """Reserved settings for the future Intelligence Core event bus."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = True
    queue_capacity: int = Field(default=1000, ge=1)


class ApplicationConfiguration(BaseModel):
    """Validated base configuration independent of a selected profile."""

    model_config = ConfigDict(extra="forbid")

    application_name: str = Field(min_length=1)
    schema_version: int = Field(ge=1)
    environment: str = Field(min_length=1)
    active_profile: str = Field(min_length=1)
    accounts: list[AccountConfiguration] = Field(default_factory=list)
    plugin_settings: dict[str, Any] = Field(default_factory=dict)
    event_settings: EventSettings = Field(default_factory=EventSettings)
    feature_flags: FeatureFlags = Field(default_factory=FeatureFlags)
