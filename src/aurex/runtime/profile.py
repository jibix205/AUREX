"""Strict, additive runtime profile validation for live handler registration."""
import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from aurex.market.models import Timeframe
from aurex.notifications import NotificationConfiguration
from aurex.risk import RiskPolicy

RUNTIME_MODES = frozenset({"paper", "demo", "live", "production"})
LIVE_RUNTIME_MODES = frozenset({"live", "production"})


def is_live_runtime_mode(mode: str) -> bool:
    """Return whether a configured mode permits broker-backed live execution."""
    return str(mode).strip().lower() in LIVE_RUNTIME_MODES


class RuntimeProfileConfiguration(BaseModel):
    """A complete explicit runtime profile; no trading defaults are inferred."""
    model_config = ConfigDict(extra="forbid", frozen=True)
    runtime_mode: str
    account_id: str = Field(min_length=1)
    broker: str = Field(min_length=1)
    server: str = Field(min_length=1)
    profile_name: str = Field(min_length=1)
    enabled_symbols: tuple[str, ...] = Field(min_length=1)
    enabled_timeframes: tuple[Timeframe, ...] = Field(min_length=1)
    enabled_strategy_plugins: tuple[str, ...]
    disabled_strategies: tuple[str, ...] = ()
    strategy_priority_overrides: dict[str, int] = Field(default_factory=dict)
    maximum_enabled_strategies: int = 0
    default_strategy_state: bool = False
    strategy_loss_limit: int = Field(default=3, ge=1)
    strategy_pause_minutes: int = Field(default=30, ge=1)
    risk_policy: RiskPolicy
    trading_schedule: dict[str, object]
    news_filter: dict[str, object]
    market_polling_interval: float = Field(gt=0)
    structure_update_interval: float = Field(gt=0)
    strategy_evaluation_interval: float = Field(gt=0)
    health_check_interval: float = Field(gt=0)
    recovery_settings: dict[str, object]
    logging_level: str = Field(min_length=1)
    notification_configuration: NotificationConfiguration = NotificationConfiguration()
    symbol_configuration: dict[str, dict[str, object]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_mode(self) -> "RuntimeProfileConfiguration":
        if self.runtime_mode not in RUNTIME_MODES:
            raise ValueError("runtime_mode must be paper, demo, live, or production.")
        return self


def load_runtime_profile(path: Path) -> RuntimeProfileConfiguration:
    """Load one explicit JSON profile; invalid/missing values block trading registration."""
    return RuntimeProfileConfiguration.model_validate(json.loads(path.read_text(encoding="utf-8")))
