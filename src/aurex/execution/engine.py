"""Safety-gated universal execution engine; only this layer submits broker orders."""
from datetime import UTC, datetime
from decimal import Decimal, ROUND_HALF_UP
from time import perf_counter
from typing import Protocol
from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.execution.models import ExecutionError, ExecutionRequest, ExecutionResult, ExecutionStatus, FillInformation, OrderSnapshot, PositionSnapshot
from aurex.execution.orders import direction, is_pending
from aurex.execution.position_manager import PositionManager
from aurex.execution.policy import BrokerExecutionPolicy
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

class UniversalExecutionEngine:
    def __init__(self, broker: ExecutionBroker, events: EventBus, knowledge: KnowledgeBaseRepository, metrics: MetricsRegistry, positions: PositionManager | None=None, policy=None) -> None:
        self._broker,self._events,self._knowledge,self._metrics,self._positions=broker,events,knowledge,metrics,positions or PositionManager()
        self._policy = policy or BrokerExecutionPolicy(broker)
    def configure_policy(self, policy) -> None:
        """Replace submission policy without changing validation, persistence, or event flow."""
        self._policy = policy
    async def execute(self, request: ExecutionRequest) -> ExecutionResult:
        started, now = perf_counter(), datetime.now(UTC)
        reason=self._validate(request)
        if reason:
            return await self._finish(request, ExecutionResult(execution_id=new_correlation_id(),status=ExecutionStatus.REJECTED,timestamp=now,latency_ms=0,error=reason,explanation=f"Execution refused: {reason}."))
        await self._event(EventType.EXECUTION_STARTED, request, {
            "request_id": request.request_id,
            "strategy": request.proposal.strategy_id,
            "timeframe": str(request.proposal.timeframe or ""),
            "direction": direction(request.order_type),
        })
        response=await self._policy.submit(request)
        latency=(perf_counter()-started)*1000
        if not bool(response.get("accepted")):
            return await self._finish(request, ExecutionResult(execution_id=new_correlation_id(),status=ExecutionStatus.REJECTED,timestamp=datetime.now(UTC),latency_ms=latency,broker_response=response,error=ExecutionError.BROKER_REJECTED,explanation=str(response.get("message","Broker rejected order."))))
        volume=self._volume(request); price=Decimal(str(response.get("fill_price") or request.requested_price or 0))
        order_id=str(response.get("order_id") or new_correlation_id()); position_id=response.get("position_id")
        status=ExecutionStatus.PENDING if is_pending(request.order_type) else ExecutionStatus.OPEN
        fill=None if status is ExecutionStatus.PENDING else FillInformation(price=price,volume=Decimal(str(response.get("filled_volume") or volume)),filled_at=datetime.now(UTC))
        result=ExecutionResult(execution_id=new_correlation_id(),status=status,timestamp=datetime.now(UTC),order_id=order_id,position_id=str(position_id) if position_id else None,fill=fill,latency_ms=latency,broker_response=response,explanation="Order accepted by broker.")
        if status is ExecutionStatus.PENDING:
            self._positions.add_order(OrderSnapshot(order_id=order_id,account_id=request.account_id,symbol=request.proposal.symbol,strategy_id=request.proposal.strategy_id,order_type=request.order_type,volume=volume,price=request.requested_price,stop_loss=request.risk_decision.validated_stop_loss,take_profit=request.risk_decision.validated_take_profit,status=status,created_at=result.timestamp,updated_at=result.timestamp))
            await self._event(EventType.ORDER_CREATED,request,{"order_id":order_id})
        else:
            pid=str(position_id or order_id)
            self._positions.add_position(PositionSnapshot(position_id=pid,account_id=request.account_id,symbol=request.proposal.symbol,strategy_id=request.proposal.strategy_id,direction=direction(request.order_type),volume=fill.volume,entry_price=fill.price,stop_loss=request.risk_decision.validated_stop_loss,take_profit=request.risk_decision.validated_take_profit,status=status,opened_at=result.timestamp,updated_at=result.timestamp))
            await self._event(EventType.POSITION_OPENED,request,{"position_id":pid})
        return await self._finish(request,result)
    async def modify(self, account_id: str, position_id: str, correlation_id: str, stop_loss: Decimal | None, take_profit: Decimal | None) -> ExecutionResult:
        """Request a broker position modification and publish only after acceptance."""
        now = datetime.now(UTC); response = await self._broker.modify_position(position_id, stop_loss, take_profit)
        if not response.get("accepted"):
            return ExecutionResult(execution_id=new_correlation_id(), status=ExecutionStatus.REJECTED, timestamp=now, latency_ms=0, broker_response=response, error=ExecutionError.BROKER_REJECTED, explanation=str(response.get("message", "Broker rejected modification.")))
        self._positions.modify_position(position_id, stop_loss, take_profit, now)
        result = ExecutionResult(execution_id=new_correlation_id(), status=ExecutionStatus.OPEN, timestamp=now, position_id=position_id, latency_ms=0, broker_response=response, explanation="Position modification accepted.")
        self._knowledge.upsert_knowledge("position_history", position_id, result.model_dump(mode="json"), now, account_id, result.execution_id)
        await self._events.publish(DomainEvent(event_id=new_correlation_id(), event_type=EventType.POSITION_MODIFIED, occurred_at=now, correlation_id=correlation_id, account_id=account_id, payload={"position_id": position_id}))
        return result

    async def close(self, account_id: str, position_id: str, correlation_id: str, volume: Decimal | None=None) -> ExecutionResult:
        now=datetime.now(UTC); response=await self._broker.close_position(position_id,volume)
        if not response.get("accepted"): return ExecutionResult(execution_id=new_correlation_id(),status=ExecutionStatus.REJECTED,timestamp=now,latency_ms=0,broker_response=response,error=ExecutionError.BROKER_REJECTED,explanation=str(response.get("message","Broker rejected close.")))
        position=self._positions.close_position(position_id,now); status=ExecutionStatus.CLOSED if position else ExecutionStatus.PARTIAL
        result=ExecutionResult(execution_id=new_correlation_id(),status=status,timestamp=now,position_id=position_id,latency_ms=0,broker_response=response,explanation="Position close accepted.")
        self._knowledge.upsert_knowledge("position_history",position_id,result.model_dump(mode="json"),now,account_id,result.execution_id)
        await self._events.publish(DomainEvent(event_id=new_correlation_id(),event_type=EventType.POSITION_CLOSED,occurred_at=now,correlation_id=correlation_id,account_id=account_id,payload={"position_id":position_id,"status":status}))
        return result
    async def cancel(self, account_id: str, order_id: str, correlation_id: str) -> ExecutionResult:
        now=datetime.now(UTC); response=await self._broker.cancel_order(order_id)
        if not response.get("accepted"): return ExecutionResult(execution_id=new_correlation_id(),status=ExecutionStatus.REJECTED,timestamp=now,latency_ms=0,broker_response=response,error=ExecutionError.BROKER_REJECTED,explanation=str(response.get("message","Broker rejected cancellation.")))
        self._positions.cancel_order(order_id,now); result=ExecutionResult(execution_id=new_correlation_id(),status=ExecutionStatus.CANCELLED,timestamp=now,order_id=order_id,latency_ms=0,broker_response=response,explanation="Order cancellation accepted.")
        self._knowledge.upsert_knowledge("order_history",order_id,result.model_dump(mode="json"),now,account_id,result.execution_id)
        await self._events.publish(DomainEvent(event_id=new_correlation_id(),event_type=EventType.ORDER_CANCELLED,occurred_at=now,correlation_id=correlation_id,account_id=account_id,payload={"order_id":order_id}))
        return result
    def _validate(self,r:ExecutionRequest)->ExecutionError|None:
        if not r.ai_decision.accepted:return ExecutionError.AI_NOT_ACCEPTED
        if not r.risk_decision.approved or not r.risk_decision.approved_lot_size:return ExecutionError.RISK_NOT_APPROVED
        if not self._broker.is_connected:return ExecutionError.BROKER_DISCONNECTED
        if not r.symbol.broker_symbol:return ExecutionError.SYMBOL_INVALID
        if not r.market.market_available:return ExecutionError.MARKET_UNAVAILABLE
        if not (r.market.session_open or r.market.continuous_market):return ExecutionError.SESSION_CLOSED
        if not r.symbol.trading_allowed:return ExecutionError.TRADING_NOT_ALLOWED
        volume=self._volume(r)
        if not r.symbol.min_volume or not r.symbol.max_volume or volume<r.symbol.min_volume or volume>r.symbol.max_volume:return ExecutionError.VOLUME_INVALID
        if r.risk_decision.validated_stop_loss is None or r.risk_decision.validated_take_profit is None:return ExecutionError.PRICE_INVALID
        return None
    @staticmethod
    def _volume(r:ExecutionRequest)->Decimal:
        step=r.symbol.volume_step or Decimal("1"); raw=r.risk_decision.approved_lot_size or Decimal("0")
        return (raw/step).to_integral_value(rounding=ROUND_HALF_UP)*step
    async def _finish(self,r:ExecutionRequest,result:ExecutionResult)->ExecutionResult:
        self._knowledge.upsert_knowledge("execution_history",result.execution_id,{"request_id":r.request_id,"strategy":r.proposal.strategy_id,"result":result.model_dump(mode="json")},result.timestamp,r.account_id,result.execution_id)
        self._metrics.increment("execution.count"); self._metrics.increment("execution.success" if result.status in {ExecutionStatus.OPEN,ExecutionStatus.PENDING} else "execution.failure"); self._metrics.gauge("execution.latency_ms",result.latency_ms); self._metrics.gauge("position.count",len(self._positions.positions(r.account_id))); self._metrics.gauge("order.count",len(self._positions.orders(r.account_id)))
        await self._event(
            EventType.EXECUTION_COMPLETED if result.status in {ExecutionStatus.OPEN, ExecutionStatus.PENDING} else EventType.EXECUTION_FAILED,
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
                "broker_message": str(result.broker_response.get("message") or result.broker_response.get("comment") or ""),
            },
        )
        return result
    async def _event(self,kind:EventType,r:ExecutionRequest,payload:dict[str,object])->None:
        await self._events.publish(DomainEvent(event_id=new_correlation_id(),event_type=kind,occurred_at=datetime.now(UTC),correlation_id=r.correlation_id,account_id=r.account_id,payload={"symbol":r.proposal.symbol,**payload}))
