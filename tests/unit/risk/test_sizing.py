from datetime import UTC, datetime
from decimal import Decimal

from aurex.core.contracts.ai_decision import DecisionScores, Recommendation
from aurex.core.contracts.strategy import TradeProposal
from aurex.core.enums import AssetClass
from aurex.infrastructure.broker.models import SymbolCapabilities
from aurex.market.models import Timeframe
from aurex.risk import AccountRiskSnapshot, PositionSizer, RiskPolicy, RiskRequest, SizingMode


def request() -> RiskRequest:
    decision = DecisionScores(trade_confidence=.8, entry_quality=.8, exit_quality=.8, structure_quality=.8, liquidity_quality=.8, market_health_score=1, session_score=1, spread_score=1, volatility_score=.8, risk_suitability_score=.8, risk_score=.2, probability_score=.8, recommendation=Recommendation.ACCEPT, accepted=True, explanation="ok")
    return RiskRequest(proposal=TradeProposal(strategy_id="test", symbol="EURUSD", direction="BUY", rationale="test", confidence_hint=.5), timeframe=Timeframe.M5, entry_price=Decimal("1.2"), stop_loss=Decimal("1.19"), take_profit=Decimal("1.22"), ai_decision=decision, symbol=SymbolCapabilities(canonical_symbol="EURUSD", broker_symbol="EURUSD", asset_class=AssetClass.FOREX, tick_size=Decimal(".0001"), tick_value=Decimal("10"), digits=5, point=Decimal(".00001"), min_volume=Decimal(".01"), max_volume=Decimal("100"), volume_step=Decimal(".01")), spread=Decimal(".0001"))


def account() -> AccountRiskSnapshot:
    return AccountRiskSnapshot(account_id="demo", balance=Decimal("10000"), equity=Decimal("10000"), free_margin=Decimal("9000"), used_margin=Decimal("0.10"), daily_risk_used_percent=Decimal("0"), weekly_loss_percent=Decimal("0"), monthly_loss_percent=Decimal("0"), peak_equity=Decimal("10000"), floating_drawdown_percent=Decimal("0"))


def test_percentage_position_sizing_is_broker_step_aligned() -> None:
    volume, percent, reason = PositionSizer().size(request(), account(), RiskPolicy(risk_per_trade_percent=Decimal("1")))
    assert volume == Decimal("0.10")
    assert percent == Decimal("1")
    assert reason is None


def test_kelly_is_disabled_by_default() -> None:
    volume, _, reason = PositionSizer().size(request(), account(), RiskPolicy(sizing_mode=SizingMode.KELLY))
    assert volume is None
    assert reason == "kelly_sizing_disabled_or_unavailable"


def test_percentage_sizing_lifts_to_broker_minimum_and_reports_actual_risk() -> None:
    tiny_account = account().model_copy(update={"balance": Decimal("100"), "equity": Decimal("100")})
    volume, percent, reason = PositionSizer().size(request(), tiny_account, RiskPolicy(risk_per_trade_percent=Decimal("1")))
    assert volume == Decimal("0.01")
    assert percent == Decimal("10.0")
    assert reason is None
