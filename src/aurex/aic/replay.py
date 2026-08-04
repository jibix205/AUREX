"""Replayable trade timelines assembled from durable AUREX intelligence records."""

import logging
from datetime import UTC, datetime

from aurex.aic.models import ReplayEvent, TradeIntelligenceRecord, TradeReplay
from aurex.aic.storage import AICStorage


class TradeReplayEngine:
    def __init__(self, storage: AICStorage, knowledge=None, metrics=None, logger=None) -> None:
        self.storage = storage
        self.knowledge = knowledge
        self.metrics = metrics
        self.logger = logger or logging.getLogger("aurex.aic.replay")

    def build(self, record: TradeIntelligenceRecord, lifecycle=()) -> TradeReplay:
        events = [
            ReplayEvent(
                timestamp=record.opened_at,
                event_type="before_entry",
                title="Before Entry",
                details={"confidence": record.confidence, "pattern": record.pattern.value},
                chart=record.chart_before[0] if record.chart_before else None,
            ),
            ReplayEvent(
                timestamp=record.opened_at,
                event_type="entry",
                title="Entry",
                details={
                    "entry": str(record.entry),
                    "stop_loss": str(record.stop_loss) if record.stop_loss else None,
                    "take_profit": str(record.take_profit) if record.take_profit else None,
                },
                chart=record.chart_during[0] if record.chart_during else None,
            ),
        ]
        for item in lifecycle:
            timestamp = item.get("timestamp") or item.get("updated_at") or record.opened_at
            if isinstance(timestamp, str):
                timestamp = datetime.fromisoformat(timestamp)
            events.append(
                ReplayEvent(
                    timestamp=timestamp,
                    event_type=str(item.get("action", "position_update")),
                    title=str(item.get("action", "Position Update")).replace("_", " ").title(),
                    details=dict(item),
                )
            )
        if record.closed_at is not None:
            events.append(
                ReplayEvent(
                    timestamp=record.closed_at,
                    event_type="exit",
                    title="Exit",
                    details={
                        "exit": str(record.exit) if record.exit else None,
                        "profit": str(record.profit),
                        "outcome": record.outcome,
                    },
                    chart=record.chart_after[0] if record.chart_after else None,
                )
            )
        replay = TradeReplay(
            trade_id=record.trade_id,
            generated_at=datetime.now(UTC),
            timeline=tuple(sorted(events, key=lambda event: event.timestamp)),
        )
        self.storage.write_json("replays", record.trade_id, replay.mod…25227 tokens truncated…t.order_type) else ExecutionStatus.OPEN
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
