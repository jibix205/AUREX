"""Safety-gated universal execution engine; the only layer authorised to submit broker mutations."""
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from time import perf_counter
from typing import Protocol

from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.execution.models import (
    ExecutionError,
    ExecutionRequest,
    ExecutionResult,
    ExecutionStatus,
    FillInformation,
    OrderSnapshot,
    PositionSnapshot,
)
from aurex.execution.orders import direction, is_pending
from aurex.execution.policy import BrokerExecutionPolicy
from aurex.execution.position_manager import PositionManager
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry


class ExecutionBroker(Protocol):
    @property
    def is_connected(self) -> bool: ...
    async def place_order(self, request: ExecutionRequest) -> dict[str, object]: ...
    async def modify_position(self, position_id: str, stop_loss: Decimal | None, take_profit: Decimal | None) -> dict[str, object]: ...
    async def close_position(self, position_id: str, volume: Decimal | None = None) -> dict[str, object]: ...
    async def cancel_order(self, order_id: str) -> dict[str, object]: ...
    async def positions(self, account_id: str) -> list[dict[str, object]]: ...
    async def orders(self, account_id: str) -> list[dict[str, object]]: ...
    async def inspect_capabilities(self) -> object: ...


class UniversalExecutionEngine:
    """Unified policy-aware execution gateway.

    Every broker-mutating operation (open, modify, close, cancel, close-all)
    MUST pass through this class.  Safety guards are evaluated for **every**
    operation, not just new orders.

    Guards (checked in order):
    1. Global kill switch – if active, all mutations are blocked.
    2. Idempotency        – duplicate request_ids return the previous result.
    3. Live identity      – for LIVE mode, account/server identity is
                           revalidated atomically before each mutation.
    4. Reconciliation     – if a barrier is attached and not cleared,
                           new order submissions are blocked.
    5. Trade/expert flags – trade_allowed and expert_trading_allowed must be
                           True for any real-money mutation.
    6. Domain validation  – AI, risk, broker connectivity, symbol, market.
    """

    def __init__(
        self,
        broker: ExecutionBroker,
        events: EventBus,
        knowledge: KnowledgeBaseRepository,
        metrics: MetricsRegistry,
        positions: PositionManager | None = None,
        policy=None,
        kill_switch=None,
        reconciliation_barrier=None,
    ) -> None:
        self._broker = broker
        self._events = events
        self._knowledge = knowledge
        self._metrics = metrics
        self._positions = positions or PositionManager()
        self._policy = policy or BrokerExecutionPolicy(broker)
        self._kill_switch = kill_switch          # Optional[GlobalKillSwitch]
        self._barrier = reconciliation_barrier   # Optional[ReconciliationBarrier]
        # Idempotency cache: request_id -> ExecutionResult
        self._submitted: dict[str, ExecutionResult] = {}
        self._mutations: dict[str, ExecutionResult] = {}

    def configure_policy(self, policy) -> None:
        """Replace submission policy without changing validation, persistence, or event flow."""
        self._policy = policy

    def configure_kill_switch(self, kill_switch) -> None:
        """Attach or replace a GlobalKillSwitch without rebuilding the engine."""
        self._kill_switch = kill_switch

    def configure_reconciliation_barrier(self, barrier) -> None:
        """Attach or replace a ReconciliationBarrier without rebuilding the engine."""
        self._barrier = barrier

    @property
    def position_manager(self) -> PositionManager:
        """Return the engine's internal PositionManager for read-only inspection (e.g. reconciliation)."""
        return self._positions

    # ------------------------------------------------------------------
    # Public mutation interface
    # ------------------------------------------------------------------

    async def execute(self, request: ExecutionRequest) -> ExecutionResult:
        started, now = perf_counter(), datetime.now(UTC)

        async def complete(result: ExecutionResult) -> ExecutionResult:
            self._submitted[request.request_id] = result
            return await self._finish(request, result)

        # Guard 1: idempotency; duplicate delivery returns the prior terminal result.
        if request.request_id in self._submitted:
            return self._submitted[request.request_id]

        # Guard 2: kill switch
        ks_error = self._check_kill_switch()
        if ks_error:
            return await complete(
                ExecutionResult(
                    execution_id=new_correlation_id(),
                    status=ExecutionStatus.REJECTED,
                    timestamp=now,
                    latency_ms=0,
                    error=ks_error,
                    explanation=f"Kill switch active: {getattr(self._kill_switch, 'reason', '')}.",
                ),
            )

        # Guard 3: reconciliation barrier (new orders only)
        if self._barrier is not None and not self._barrier.cleared:
            return await complete(
                ExecutionResult(
                    execution_id=new_correlation_id(),
                    status=ExecutionStatus.REJECTED,
                    timestamp=now,
                    latency_ms=0,
                    error=ExecutionError.RECONCILIATION_BARRIER,
                    explanation=f"Reconciliation barrier active: {self._barrier.failure_reason}",
                ),
            )

        # Guard 4: live account identity and terminal trade flags
        identity_error = await self._live_identity_guard(request.account_id)
        if identity_error:
            return await complete(
                ExecutionResult(
                    execution_id=new_correlation_id(),
                    status=ExecutionStatus.REJECTED,
                    timestamp=now,
                    latency_ms=0,
                    error=identity_error,
                    explanation="Account identity check failed before order submission.",
                ),
            )

        # Guard 5: domain validation
        reason = self._validate(request)
        if reason:
            return await complete(
                ExecutionResult(
                    execution_id=new_correlation_id(),
                    status=ExecutionStatus.REJECTED,
                    timestamp=now,
                    latency_ms=0,
                    error=reason,
                    explanation=f"Execution refused: {reason}.",
                ),
            )

        await self._event(EventType.EXECUTION_STARTED, request, {
            "request_id": request.request_id,
            "strategy": request.proposal.strategy_id,
            "timeframe": str(request.proposal.timeframe or ""),
            "direction": direction(request.order_type),
        })

        response = await self._policy.submit(request)
        latency = (perf_counter() - started) * 1000

        if not bool(response.get("accepted")):
            return await complete(
                ExecutionResult(
                    execution_id=new_correlation_id(),
                    status=ExecutionStatus.REJECTED,
                    timestamp=datetime.now(UTC),
                    latency_ms=latency,
                    broker_response=response,
                    error=ExecutionError.BROKER_REJECTED,
                    explanation=str(response.get("message", "Broker rejected order.")),
                ),
            )

        volume = self._volume(request)
        price = Decimal(str(response.get("fill_price") or request.requested_price or 0))
        order_id = str(response.get("order_id") or new_correlation_id())
        position_id = response.get("position_id")
        status = ExecutionStatus.PENDING if is_pending(request.order_type) else ExecutionStatus.OPEN
        fill = (
            None
            if status is ExecutionStatus.PENDING
            else FillInformation(
                price=price,
                volume=Decimal(str(response.get("filled_volume") or volume)),
                filled_at=datetime.now(UTC),
            )
        )
        result = ExecutionResult(
            execution_id=new_correlation_id(),
            status=status,
            timestamp=datetime.now(UTC),
            order_id=order_id,
            position_id=str(position_id) if position_id else None,
            fill=fill,
            latency_ms=latency,
            broker_response=response,
            explanation="Order accepted by broker.",
        )
        if status is ExecutionStatus.PENDING:
            self._positions.add_order(OrderSnapshot(
                order_id=order_id,
                account_id=request.account_id,
                symbol=request.proposal.symbol,
                strategy_id=request.proposal.strategy_id,
                order_type=request.order_type,
                volume=volume,
                price=request.requested_price,
                stop_loss=request.risk_decision.validated_stop_loss,
                take_profit=request.risk_decision.validated_take_profit,
                status=status,
                created_at=result.timestamp,
                updated_at=result.timestamp,
            ))
            await self._event(EventType.ORDER_CREATED, request, {"order_id": order_id})
        else:
            pid = str(position_id or order_id)
            self._positions.add_position(PositionSnapshot(
                position_id=pid,
                account_id=request.account_id,
                symbol=request.proposal.symbol,
                strategy_id=request.proposal.strategy_id,
                direction=direction(request.order_type),
                volume=fill.volume,
                entry_price=fill.price,
                stop_loss=request.risk_decision.validated_stop_loss,
                take_profit=request.risk_decision.validated_take_profit,
                status=status,
                opened_at=result.timestamp,
                updated_at=result.timestamp,
            ))
            await self._event(EventType.POSITION_OPENED, request, {
                "position_id": pid,
                "order_id": order_id,
                "fill_price": str(fill.price),
                "volume": str(fill.volume),
            })

        return await complete(result)

    async def modify(
        self,
        account_id: str,
        position_id: str,
        correlation_id: str,
        stop_loss: Decimal | None,
        take_profit: Decimal | None,
        mutation_id: str | None = None,
    ) -> ExecutionResult:
        now = datetime.now(UTC)
        key = self._mutation_key(
            "modify", account_id, position_id, correlation_id, mutation_id,
            stop_loss=stop_loss, take_profit=take_profit,
        )
        if key in self._mutations:
            return self._mutations[key]

        ks_error = self._check_kill_switch()
        if ks_error:
            result = ExecutionResult(
                execution_id=new_correlation_id(),
                status=ExecutionStatus.REJECTED,
                timestamp=now,
                latency_ms=0,
                error=ks_error,
                explanation=f"Kill switch active: {getattr(self._kill_switch, 'reason', '')}.",
            )
            self._mutations[key] = result
            return result

        # Live identity guard for modify
        identity_error = await self._live_identity_guard(account_id)
        if identity_error:
            result = ExecutionResult(
                execution_id=new_correlation_id(),
                status=ExecutionStatus.REJECTED,
                timestamp=now,
                latency_ms=0,
                error=identity_error,
                explanation="Account identity check failed before modify.",
            )
            self._mutations[key] = result
            return result

        response = await self._broker.modify_position(position_id, stop_loss, take_profit)
        accepted = bool(response.get("accepted")) or response.get("retcode") in (10009, 10008)
        status = ExecutionStatus.OPEN if accepted else ExecutionStatus.REJECTED
        if accepted:
            self._positions.update_position(position_id, stop_loss=stop_loss, take_profit=take_profit, updated_at=now)
        result = ExecutionResult(
            execution_id=new_correlation_id(),
            status=status,
            timestamp=now,
            position_id=position_id,
            latency_ms=0,
            broker_response=dict(response),
            error=ExecutionError.BROKER_REJECTED if not accepted else None,
            explanation="Modify accepted." if accepted else str(response.get("message", "Broker rejected modify.")),
        )
        self._knowledge.upsert_knowledge(
            "position_modify_history", position_id,
            result.model_dump(mode="json"), now, account_id, result.execution_id,
        )
        await self._events.publish(DomainEvent(
            event_id=new_correlation_id(), event_type=EventType.POSITION_MODIFIED,
            occurred_at=now, correlation_id=correlation_id, account_id=account_id,
            payload={"position_id": position_id, "status": str(status)},
        ))
        self._mutations[key] = result
        return result

    async def close(
        self,
        account_id: str,
        position_id: str,
        correlation_id: str,
        volume: Decimal | None = None,
        mutation_id: str | None = None,
    ) -> ExecutionResult:
        now = datetime.now(UTC)
        key = self._mutation_key(
            "close", account_id, position_id, correlation_id, mutation_id, volume=volume
        )
        if key in self._mutations:
            return self._mutations[key]

        ks_error = self._check_kill_switch()
        if ks_error:
            result = ExecutionResult(
                execution_id=new_correlation_id(),
                status=ExecutionStatus.REJECTED,
                timestamp=now,
                latency_ms=0,
                error=ks_error,
                explanation=f"Kill switch active: {getattr(self._kill_switch, 'reason', '')}.",
            )
            self._mutations[key] = result
            return result

        identity_error = await self._live_identity_guard(account_id)
        if identity_error:
            result = ExecutionResult(
                execution_id=new_correlation_id(),
                status=ExecutionStatus.REJECTED,
                timestamp=now,
                latency_ms=0,
                error=identity_error,
                explanation="Account identity check failed before close.",
            )
            self._mutations[key] = result
            return result

        response = await self._broker.close_position(position_id, volume)
        partial = volume is not None
        accepted = bool(response.get("accepted"))
        status = (
            ExecutionStatus.PARTIAL if partial and accepted
            else ExecutionStatus.CLOSED if accepted
            else ExecutionStatus.REJECTED
        )
        if accepted:
            if partial:
                self._positions.partially_close_position(position_id, volume, now)
            else:
                self._positions.close_position(position_id, now)
        result = ExecutionResult(
            execution_id=new_correlation_id(),
            status=status,
            timestamp=now,
            position_id=position_id,
            latency_ms=0,
            broker_response=dict(response),
            error=ExecutionError.BROKER_REJECTED if not accepted else None,
            explanation="Close accepted." if accepted else str(response.get("message", "Broker rejected close.")),
        )
        self._knowledge.upsert_knowledge(
            "position_close_history", position_id,
            result.model_dump(mode="json"), now, account_id, result.execution_id,
        )
        await self._events.publish(DomainEvent(
            event_id=new_correlation_id(), event_type=EventType.POSITION_CLOSED,
            occurred_at=now, correlation_id=correlation_id, account_id=account_id,
            payload={"position_id": position_id, "status": str(status)},
        ))
        self._mutations[key] = result
        return result

    async def close_all(
        self,
        account_id: str,
        position_ids: tuple[str, ...],
        correlation_id: str,
        mutation_id: str | None = None,
    ) -> list[ExecutionResult]:
        """Close multiple positions through the gateway; each is individually guarded."""
        results = []
        for position_id in position_ids:
            child_mutation_id = f"{mutation_id}:{position_id}" if mutation_id else None
            result = await self.close(
                account_id, position_id, correlation_id, mutation_id=child_mutation_id
            )
            results.append(result)
        return results

    async def cancel(
        self,
        account_id: str,
        order_id: str,
        correlation_id: str,
        mutation_id: str | None = None,
    ) -> ExecutionResult:
        now = datetime.now(UTC)
        key = self._mutation_key("cancel", account_id, order_id, correlation_id, mutation_id)
        if key in self._mutations:
            return self._mutations[key]

        ks_error = self._check_kill_switch()
        if ks_error:
            result = ExecutionResult(
                execution_id=new_correlation_id(),
                status=ExecutionStatus.REJECTED,
                timestamp=now,
                latency_ms=0,
                error=ks_error,
                explanation=f"Kill switch active: {getattr(self._kill_switch, 'reason', '')}.",
            )
            self._mutations[key] = result
            return result

        identity_error = await self._live_identity_guard(account_id)
        if identity_error:
            result = ExecutionResult(
                execution_id=new_correlation_id(),
                status=ExecutionStatus.REJECTED,
                timestamp=now,
                latency_ms=0,
                error=identity_error,
                explanation="Account identity check failed before cancel.",
            )
            self._mutations[key] = result
            return result

        response = await self._broker.cancel_order(order_id)
        if not response.get("accepted"):
            result = ExecutionResult(
                execution_id=new_correlation_id(),
                status=ExecutionStatus.REJECTED,
                timestamp=now,
                latency_ms=0,
                broker_response=dict(response),
                error=ExecutionError.BROKER_REJECTED,
                explanation=str(response.get("message", "Broker rejected cancellation.")),
            )
            self._mutations[key] = result
            return result
        self._positions.cancel_order(order_id, now)
        result = ExecutionResult(
            execution_id=new_correlation_id(),
            status=ExecutionStatus.CANCELLED,
            timestamp=now,
            order_id=order_id,
            latency_ms=0,
            broker_response=dict(response),
            explanation="Order cancellation accepted.",
        )
        self._knowledge.upsert_knowledge(
            "order_history", order_id,
            result.model_dump(mode="json"), now, account_id, result.execution_id,
        )
        await self._events.publish(DomainEvent(
            event_id=new_correlation_id(), event_type=EventType.ORDER_CANCELLED,
            occurred_at=now, correlation_id=correlation_id, account_id=account_id,
            payload={"order_id": order_id},
        ))
        self._mutations[key] = result
        return result

    async def emergency_liquidate(
        self,
        account_id: str,
        position_ids: tuple[str, ...],
        correlation_id: str,
        reason: str = "emergency_liquidation",
    ) -> list[ExecutionResult]:
        """Activate kill switch then close all known positions.

        The kill switch is activated FIRST so that no new orders can slip
        through while liquidation is in progress.  It remains active after
        completion and must be manually deactivated by the operator.
        """
        if self._kill_switch is not None:
            self._kill_switch.activate(reason)
        results = []
        for position_id in position_ids:
            # Bypass kill-switch check here because we are IN the liquidation
            # sequence; identity guard still applies.
            identity_error = await self._live_identity_guard(account_id)
            if identity_error:
                now = datetime.now(UTC)
                results.append(ExecutionResult(
                    execution_id=new_correlation_id(),
                    status=ExecutionStatus.REJECTED,
                    timestamp=now,
                    latency_ms=0,
                    error=identity_error,
                    explanation="Identity guard failed during emergency liquidation.",
                ))
                continue
            response = await self._broker.close_position(position_id)
            now = datetime.now(UTC)
            accepted = bool(response.get("accepted"))
            if accepted:
                self._positions.close_position(position_id, now)
            results.append(ExecutionResult(
                execution_id=new_correlation_id(),
                status=ExecutionStatus.CLOSED if accepted else ExecutionStatus.REJECTED,
                timestamp=now,
                latency_ms=0,
                broker_response=dict(response),
                explanation="Emergency liquidation close accepted." if accepted else str(response.get("message", "")),
            ))
        return results

    # ------------------------------------------------------------------
    # Internal guards
    # ------------------------------------------------------------------

    def _check_kill_switch(self) -> ExecutionError | None:
        if self._kill_switch is not None and self._kill_switch.is_active:
            self._metrics.increment("execution.kill_switch_blocked")
            return ExecutionError.KILL_SWITCH_ACTIVE
        return None

    async def _live_identity_guard(self, account_id: str) -> ExecutionError | None:
        """For LIVE-mode accounts, verify identity before every mutation."""
        # We only enforce the identity guard when the broker has inspect_capabilities.
        inspect = getattr(self._broker, "inspect_capabilities", None)
        if inspect is None:
            return None
        try:
            report = await inspect()
        except Exception:  # noqa: BLE001 - any broker inspection failure must fail closed.
            self._metrics.increment("execution.identity_check_failed")
            return ExecutionError.ACCOUNT_IDENTITY_UNVERIFIED
        account = getattr(report, "account", None)
        if account is None:
            self._metrics.increment("execution.identity_check_failed")
            return ExecutionError.ACCOUNT_IDENTITY_UNVERIFIED
        reported_account = str(getattr(account, "account_number", "") or "")
        account_type = str(getattr(account, "account_type", "") or "")
        # Only enforce strict identity validation on real-money (live) accounts.
        if account_type != "live":
            return None
        if reported_account and account_id and reported_account != str(account_id):
            self._metrics.increment("execution.identity_mismatch")
            return ExecutionError.ACCOUNT_IDENTITY_MISMATCH
        trade_allowed = getattr(account, "trading_allowed", None)
        expert_allowed = getattr(account, "expert_trading_allowed", None)
        if trade_allowed is not None and not trade_allowed:
            return ExecutionError.TRADE_NOT_ALLOWED
        if expert_allowed is not None and not expert_allowed:
            return ExecutionError.EXPERT_TRADING_NOT_ALLOWED
        return None

    @staticmethod
    def _mutation_key(
        action: str,
        account_id: str,
        target_id: str,
        correlation_id: str,
        mutation_id: str | None = None,
        **payload: object,
    ) -> str:
        if mutation_id:
            return f"{action}:{account_id}:{mutation_id}"
        parts = [
            action,
            str(account_id),
            str(target_id),
            str(correlation_id),
            *[f"{key}={payload[key]}" for key in sorted(payload)],
        ]
        return "|".join(parts)

    def _validate(self, r: ExecutionRequest) -> ExecutionError | None:
        if not r.ai_decision.accepted:
            return ExecutionError.AI_NOT_ACCEPTED
        if not r.risk_decision.approved or not r.risk_decision.approved_lot_size:
            return ExecutionError.RISK_NOT_APPROVED
        if not self._broker.is_connected:
            return ExecutionError.BROKER_DISCONNECTED
        if not r.symbol.broker_symbol:
            return ExecutionError.SYMBOL_INVALID
        if not r.market.market_available:
            return ExecutionError.MARKET_UNAVAILABLE
        if not (r.market.session_open or r.market.continuous_market):
            return ExecutionError.SESSION_CLOSED
        if not r.symbol.trading_allowed:
            return ExecutionError.TRADING_NOT_ALLOWED
        volume = self._volume(r)
        if (
            not r.symbol.min_volume
            or not r.symbol.max_volume
            or volume < r.symbol.min_volume
            or volume > r.symbol.max_volume
        ):
            return ExecutionError.VOLUME_INVALID
        if r.risk_decision.validated_stop_loss is None or r.risk_decision.validated_take_profit is None:
            return ExecutionError.PRICE_INVALID
        return None

    @staticmethod
    def _volume(r: ExecutionRequest) -> Decimal:
        step = r.symbol.volume_step or Decimal(1)
        raw = r.risk_decision.approved_lot_size or Decimal(0)
        return (raw / step).to_integral_value(rounding=ROUND_HALF_UP) * step

    async def _finish(self, r: ExecutionRequest, result: ExecutionResult) -> ExecutionResult:
        self._knowledge.upsert_knowledge(
            "execution_history",
            result.execution_id,
            {"request_id": r.request_id, "strategy": r.proposal.strategy_id, "result": result.model_dump(mode="json")},
            result.timestamp,
            r.account_id,
            result.execution_id,
        )
        self._metrics.increment("execution.count")
        self._metrics.increment(
            "execution.success"
            if result.status in {ExecutionStatus.OPEN, ExecutionStatus.PENDING}
            else "execution.failure"
        )
        self._metrics.gauge("execution.latency_ms", result.latency_ms)
        self._metrics.gauge("position.count", len(self._positions.positions(r.account_id)))
        self._metrics.gauge("order.count", len(self._positions.orders(r.account_id)))
        await self._event(
            EventType.EXECUTION_COMPLETED
            if result.status in {ExecutionStatus.OPEN, ExecutionStatus.PENDING}
            else EventType.EXECUTION_FAILED,
            r,
            {
                "execution_id": result.execution_id,
                "status": str(result.status),
                "error": str(result.error) if result.error else None,
                "explanation": result.explanation,
                "order_id": result.order_id,
                "position_id": result.position_id,
                "latency_ms": result.latency_ms,
                "volume": str(result.fill.volume) if result.fill else None,
                "price": str(result.fill.price) if result.fill else None,
                "stop_loss": str(r.risk_decision.validated_stop_loss),
                "take_profit": str(r.risk_decision.validated_take_profit),
                "strategy": r.proposal.strategy_id,
                "timeframe": str(r.proposal.timeframe or ""),
                "direction": direction(r.order_type),
                "broker_message": str(
                    result.broker_response.get("message")
                    or result.broker_response.get("comment")
                    or ""
                ),
            },
        )
        return result

    async def _event(self, kind: EventType, r: ExecutionRequest, payload: dict[str, object]) -> None:
        await self._events.publish(DomainEvent(
            event_id=new_correlation_id(),
            event_type=kind,
            occurred_at=datetime.now(UTC),
            correlation_id=r.correlation_id,
            account_id=r.account_id,
            payload={"symbol": r.proposal.symbol, **payload},
        ))

