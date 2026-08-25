"""Final non-execution risk authority using only supplied normalized information."""

from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from time import perf_counter

from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.market.models import MarketHealth
from aurex.observability import MetricsRegistry
from aurex.risk.models import (
    AccountRiskSnapshot,
    ExposureImpact,
    RiskDecision,
    RiskPolicy,
    RiskRequest,
)
from aurex.risk.sizing import PositionSizer


class InstitutionalRiskEngine:
    """Evaluates risk policy and produces an explainable decision, never an order."""

    def __init__(self, events: EventBus, knowledge: KnowledgeBaseRepository, metrics: MetricsRegistry, sizer: PositionSizer | None = None) -> None:
        self._events, self._knowledge, self._metrics, self._sizer = events, knowledge, metrics, sizer or PositionSizer()

    async def evaluate(self, request: RiskRequest, account: AccountRiskSnapshot, policy: RiskPolicy, correlation_id: str | None = None) -> RiskDecision:
        """Validate a proposal against independent account, market, broker, and exposure limits."""
        started, now, reasons = perf_counter(), datetime.now(UTC), []
        volume, risk_percent, sizing_reason = self._sizer.size(request, account, policy)
        if sizing_reason: reasons.append(sizing_reason)
        stop, target, price_reason = self._validate_prices(request)
        if price_reason: reasons.append(price_reason)
        reasons.extend(self._policy_reasons(request, account, policy, risk_percent, volume))
        impact = self._impact(request, account, volume or Decimal(0))
        margin = self._margin(request, account, volume)
        if margin is not None and account.free_margin - margin < policy.min_free_margin: reasons.append("insufficient_free_margin")
        if margin is not None and account.equity > 0 and (account.used_margin + margin) / account.equity * Decimal(100) > policy.max_leverage_utilization_percent: reasons.append("leverage_utilization_limit")
        approved = not reasons
        decision = RiskDecision(decision_id=new_correlation_id(), timestamp=now, approved=approved, rejection_reasons=tuple(reasons),
            approved_risk_percent=risk_percent if approved else Decimal(0), approved_lot_size=volume if approved else None,
            validated_stop_loss=stop if approved else None, validated_take_profit=target if approved else None, margin_estimate=margin,
            exposure_impact=impact, explanation=self._explain(approved, reasons, volume, risk_percent, margin))
        account_id, corr = account.account_id, correlation_id or new_correlation_id()
        self._knowledge.upsert_knowledge("risk_decision", f"{request.proposal.symbol}:{now.isoformat()}", {"timeframe": request.timeframe.value, "strategy": request.proposal.strategy_id, "correlation_id": corr, "decision": decision.model_dump(mode="json")}, now, account_id, decision.decision_id)
        self._metrics.increment("risk.decisions")
        self._metrics.increment("risk.approved" if approved else "risk.rejected")
        self._metrics.gauge("risk.approved_percent", float(risk_percent if approved else 0))
        self._metrics.gauge("risk.margin_utilization_percent", float((account.used_margin + (margin or 0)) / account.equity * 100))
        await self._publish(EventType.RISK_APPROVED if approved else EventType.RISK_REJECTED, decision, request, account_id, corr)
        if reasons:
            for reason in reasons: self._metrics.increment(f"risk.rejection.{reason}")
            await self._publish(EventType.RISK_LIMIT_TRIGGERED, decision, request, account_id, corr)
        await self._publish(EventType.EXPOSURE_UPDATED, decision, request, account_id, corr)
        self._metrics.gauge("risk.decision_latency_ms", (perf_counter() - started) * 1000)
        return decision

    def _validate_prices(self, request: RiskRequest) -> tuple[Decimal | None, Decimal | None, str | None]:
        symbol, step = request.symbol, request.symbol.tick_size
        if not step or not symbol.digits: return None, None, "symbol_price_specification_missing"
        buy = request.proposal.direction.upper() == "BUY"
        if (buy and not (request.stop_loss < request.entry_price < request.take_profit)) or (not buy and not (request.take_profit < request.entry_price < request.stop_loss)):
            return None, None, "stop_loss_or_take_profit_direction_invalid"
        minimum = Decimal(symbol.stops_level or 0) * (symbol.point or step)
        if abs(request.entry_price - request.stop_loss) < minimum: return None, None, "broker_minimum_stop_distance"
        align = lambda value: (value / step).to_integral_value(rounding=ROUND_HALF_UP) * step
        return align(request.stop_loss), align(request.take_profit), None

    def _policy_reasons(self, request: RiskRequest, account: AccountRiskSnapshot, policy: RiskPolicy, risk: Decimal, volume: Decimal | None) -> list[str]:
        positions = account.positions; reasons: list[str] = []
        drawdown = (account.peak_equity - account.equity) / account.peak_equity * Decimal(100)
        if not request.ai_decision.accepted: reasons.append("ai_decision_not_accepted")
        if risk > policy.risk_per_trade_percent: reasons.append("max_risk_per_trade")
        if account.daily_risk_used_percent + risk > policy.max_daily_risk_percent: reasons.append("max_daily_risk")
        if account.weekly_loss_percent >= policy.max_weekly_loss_percent: reasons.append("max_weekly_loss")
        if account.monthly_loss_percent >= policy.max_monthly_loss_percent: reasons.append("max_monthly_loss")
        if drawdown >= policy.max_drawdown_percent: reasons.append("max_account_drawdown")
        if account.floating_drawdown_percent >= policy.max_floating_drawdown_percent: reasons.append("max_floating_drawdown")
        if len(positions) >= policy.max_positions: reasons.append("max_simultaneous_positions")
        if sum(p.symbol == request.proposal.symbol for p in positions) >= policy.max_positions_per_symbol: reasons.append("max_positions_per_symbol")
        if sum(p.asset_class == request.symbol.asset_class for p in positions) >= policy.max_positions_per_asset_class: reasons.append("max_positions_per_asset_class")
        if request.correlation_group:
            correlated = sum(p.exposure for p in positions if p.correlation_group == request.correlation_group)
            proposed = request.entry_price * (volume or Decimal(0)) * (request.symbol.contract_size or Decimal(1))
            if (correlated + proposed) / account.balance * 100 > policy.max_correlation_exposure_percent:
                reasons.append("max_correlation_exposure")
        if policy.max_spread is not None and request.spread > policy.max_spread: reasons.append("spread_limit")
        if policy.require_healthy_market and (request.market is None or request.market.health is not MarketHealth.HEALTHY): reasons.append("market_health_invalid")
        if policy.require_open_session and (request.market is None or not (request.market.session_open or request.market.continuous_market)): reasons.append("session_restricted")
        if policy.require_news_allowed and not request.news_allowed: reasons.append("news_filter_restricted")
        if policy.require_schedule_allowed and not request.schedule_allowed: reasons.append("trading_schedule_restricted")
        return reasons

    @staticmethod
    def _impact(request: RiskRequest, account: AccountRiskSnapshot, volume: Decimal) -> ExposureImpact:
        added = request.entry_price * volume * (request.symbol.contract_size or Decimal(1))
        positions = account.positions
        group = request.correlation_group
        return ExposureImpact(total_exposure=sum(p.exposure for p in positions) + added, symbol_exposure=sum(p.exposure for p in positions if p.symbol == request.proposal.symbol) + added, asset_class_exposure=sum(p.exposure for p in positions if p.asset_class == request.symbol.asset_class) + added, strategy_exposure=sum(p.exposure for p in positions if p.strategy_id == request.proposal.strategy_id) + added, direction_exposure=sum(p.exposure for p in positions if p.direction == request.proposal.direction) + added, correlation_exposure=sum(p.exposure for p in positions if group and p.correlation_group == group) + added)

    @staticmethod
    def _margin(request: RiskRequest, account: AccountRiskSnapshot, volume: Decimal | None) -> Decimal | None:
        if volume is None:
            return None
        if request.symbol.margin_initial is not None and request.symbol.margin_initial > 0:
            return volume * request.symbol.margin_initial
        if account.leverage is None or not request.symbol.contract_size:
            return None
        notional = request.entry_price * volume * request.symbol.contract_size
        return notional / account.leverage

    @staticmethod
    def _explain(approved: bool, reasons: list[str], volume: Decimal | None, risk: Decimal, margin: Decimal | None) -> str:
        return (f"Risk approved: {risk}% risk, {volume} volume, estimated margin {margin}." if approved else "Risk rejected: " + "; ".join(reasons) + ".")

    async def _publish(self, kind: EventType, decision: RiskDecision, request: RiskRequest, account_id: str, correlation_id: str) -> None:
        await self._events.publish(DomainEvent(event_id=new_correlation_id(), event_type=kind, occurred_at=decision.timestamp, correlation_id=correlation_id, account_id=account_id, payload={"symbol": request.proposal.symbol, "strategy": request.proposal.strategy_id, "decision_id": decision.decision_id, "approved": decision.approved, "reasons": list(decision.rejection_reasons)}))
