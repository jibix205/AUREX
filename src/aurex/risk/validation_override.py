"""Ephemeral risk overrides used only by read-only validation runs."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from aurex.risk.models import RiskPolicy


@dataclass
class OneDayRiskOverride:
    """A cancellable, automatically expiring in-memory risk-policy view."""

    base_policy: RiskPolicy
    risk_ratio: Decimal = Decimal("0.5")
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    duration: timedelta = timedelta(days=1)
    _cancelled: bool = field(default=False, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.started_at.tzinfo is None:
            self.started_at = self.started_at.replace(tzinfo=UTC)
        self.risk_ratio = Decimal(str(self.risk_ratio))
        if not Decimal("0") < self.risk_ratio <= Decimal("1"):
            raise ValueError("risk_ratio must be greater than 0 and at most 1.")
        if self.duration <= timedelta(0):
            raise ValueError("duration must be positive.")

    @property
    def expires_at(self) -> datetime:
        return self.started_at + self.duration

    @property
    def configured_risk_percent(self) -> Decimal:
        return self.risk_ratio * Decimal("100")

    def is_active(self, now: datetime | None = None) -> bool:
        if self._cancelled:
            return False
        moment = now or datetime.now(UTC)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=UTC)
        return moment < self.expires_at

    def policy(self, now: datetime | None = None) -> RiskPolicy:
        if not self.is_active(now):
            return self.base_policy
        return self.base_policy.model_copy(update={"risk_per_trade_percent": self.configured_risk_percent})

    def cancel(self) -> None:
        self._cancelled = True

    def status(self, now: datetime | None = None) -> dict[str, object]:
        moment = now or datetime.now(UTC)
        active = self.is_active(moment)
        return {"active": active, "configured_risk": "50% of equity" if active else "profile default", "expires_at": self.expires_at.isoformat(), "cancelled": self._cancelled}
