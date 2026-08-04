"""Pure broker-neutral sizing calculations; no execution side effects."""

from decimal import Decimal, ROUND_DOWN

from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.risk.models import AccountRiskSnapshot, RiskPolicy, RiskRequest, SizingMode


class PositionSizer:
    """Returns a normalized volume recommendation based on supplied contract metadata."""

    def size(self, request: RiskRequest, account: AccountRiskSnapshot, policy: RiskPolicy) -> tuple[Decimal | None, Decimal, str | None]:
        """Return volume, risk percentage, and a rejection reason when sizing is impossible."""
        symbol = request.symbol
        if not symbol.tick_size or not symbol.tick_value or not symbol.volume_step:
            return None, Decimal("0"), "symbol_tick_or_volume_specification_missing"
        distance = abs(request.entry_price - request.stop_loss)
        if distance <= 0:
            return None, Decimal("0"), "stop_loss_distance_invalid"
        risk_per_lot = distance / symbol.tick_size * symbol.tick_value
        if risk_per_lot <= 0:
            return None, Decimal("0"), "risk_per_lot_invalid"
        if policy.sizing_mode is SizingMode.FIXED_LOT:
            raw, money = policy.fixed_lot, policy.fixed_lot * risk_per_lot
        else:
            money = policy.fixed_risk_money if policy.sizing_mode is SizingMode.FIXED_MONEY else account.balance * policy.risk_per_trade_percent / Decimal("100")
            if policy.sizing_mode is SizingMode.VOLATILITY_ADJUSTED:
                money *= max(Decimal("0"), min(Decimal("1"), request.volatility_factor))
            elif policy.sizing_mode is SizingMode.ATR_BASED and request.atr_distance:
                risk_per_lot = request.atr_distance / symbol.tick_size * symbol.tick_value
            elif policy.sizing_mode is SizingMode.KELLY:
                if not policy.kelly_enabled or request.kelly_fraction is None:
                    return None, Decimal("0"), "kelly_sizing_disabled_or_unavailable"
                money = account.balance * max(Decimal("0"), request.kelly_fraction)
            raw = money / risk_per_lot
        volume = (raw / symbol.volume_step).to_integral_value(rounding=ROUND_DOWN) * symbol.volume_step
        if symbol.min_volume and volume < symbol.min_volume:
            volume = symbol.min_volume
            actual_money = volume * risk_per_lot
            return volume, actual_money / account.balance * Decimal("100"), None
        if symbol.max_volume and volume > symbol.max_volume:
            volume = symbol.max_volume
        actual_money = volume * risk_per_lot
        return volume, actual_money / account.balance * Decimal("100"), None
