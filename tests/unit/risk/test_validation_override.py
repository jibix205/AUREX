from datetime import UTC, datetime, timedelta
from decimal import Decimal

from aurex.risk import OneDayRiskOverride, RiskPolicy


def test_override_is_in_memory_and_converts_ratio_to_percent_points():
    started = datetime(2026, 1, 1, tzinfo=UTC)
    base = RiskPolicy(risk_per_trade_percent=Decimal("1"))
    override = OneDayRiskOverride(base, started_at=started)

    active = override.policy(started + timedelta(hours=23))

    assert active.risk_per_trade_percent == Decimal("50")
    assert base.risk_per_trade_percent == Decimal("1")


def test_override_returns_to_normal_after_one_day_or_cancel():
    started = datetime(2026, 1, 1, tzinfo=UTC)
    base = RiskPolicy(risk_per_trade_percent=Decimal("1"))
    override = OneDayRiskOverride(base, started_at=started)

    assert override.policy(started + timedelta(days=1)) is base
    override = OneDayRiskOverride(base, started_at=started)
    override.cancel()
    assert override.policy(started + timedelta(minutes=1)) is base
    assert override.status(started + timedelta(minutes=1))["active"] is False
