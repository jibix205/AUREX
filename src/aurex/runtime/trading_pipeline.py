"""Public-interface composition of the deterministic trading pipeline."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_DOWN, Decimal

from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id


@dataclass(frozen=True)
class PipelineResult:
    proposals: tuple
    coordinated: tuple
    news_accepted: tuple
    adaptive_accepted: tuple
    ai_approved: tuple
    risk_approved: tuple
    executions: tuple


class RuntimeTradingPipeline:
    def __init__(
        self,
        plugins,
        coordinator,
        news_filter,
        adaptive,
        ai,
        risk,
        execution,
        context_factory,
        risk_request_factory,
        execution_request_factory,
        events,
        metrics=None,
        strategy_guard=None,
    ):
        self.plugins = plugins
        self.coordinator = coordinator
        self.news_filter = news_filter
        self.adaptive = adaptive
        self.ai = ai
        self.risk = risk
        self.execution = execution
        self.context_factory = context_factory
        self.risk_request_factory = risk_request_factory
        self.execution_request_factory = execution_request_factory
        self.events = events
        self.metrics = metrics
        self.strategy_guard = strategy_guard
        self._execution_cooldown = timedelta(minutes=15)
        self._rejection_cooldown = timedelta(minutes=2)
        self._last_execution = {}
        self._last_rejection = {}
        self.last_run_at = None
        self.last_result = None
        self.last_strategy_errors = ()
        self.last_temporarily_paused = ()
        self._last_logged_summary = None
        self._last_scan_heartbeat = None
        self._scan_heartbeat_interval = timedelta(minutes=5)
        self._logger = logging.getLogger("aurex.runtime.trading_pipeline")

    async def run(self):
        proposals = []
        strategy_errors = []
        temporarily_paused = []
        await self._event(EventType.RUNTIME_PIPELINE_STARTED, {})
        if self.metrics:
            self.metrics.increment("pipeline_runs")

        if self.strategy_guard is not None:
            for transition in self.strategy_guard.refresh():
                await self._event("runtime.pipeline.strategy_pause_changed", transition)

        for record in self.plugins.enabled():
            strategy_id = getattr(record.plugin, "strategy_id", "unknown")
            if self.strategy_guard is not None and self.strategy_guard.is_paused(strategy_id):
                temporarily_paused.append(strategy_id)
                if self.metrics:
                    self.metrics.increment(f"strategy.{strategy_id}.temporary_pause_skips")
                continue
            try:
                context = await self.context_factory(record.plugin)
                generated = await record.plugin.evaluate(context)
                proposals.extend(generated)
                if self.metrics:
                    self.metrics.increment(f"strategy.{strategy_id}.evaluations")
                    self.metrics.increment(f"strategy.{strategy_id}.proposals", len(generated))
                await self._event(
                    "runtime.pipeline.proposal_collected",
                    {"strategy": strategy_id, "count": len(generated)},
                )
            except Exception as error:
                strategy_errors.append((strategy_id, str(error)))
                if self.metrics:
                    self.metrics.increment(f"strategy.{strategy_id}.errors")
                await self._event(
                    EventType.RUNTIME_PIPELINE_FAILED,
                    {"strategy": strategy_id, "error": str(error)},
                )

        self.last_temporarily_paused = tuple(temporarily_paused)
        await self._event("runtime.pipeline.strategies_evaluated", {"count": len(proposals)})
        if not proposals:
            await self._event(EventType.RUNTIME_PIPELINE_FINISHED, {"count": 0})
            return self._complete(PipelineResult((), (), (), (), (), (), ()), strategy_errors)

        coordinated = self.coordinator.coordinate(tuple(proposals))
        await self._event(
            EventType.RUNTIME_PIPELINE_COORDINATOR_COMPLETE,
            {"count": len(coordinated.accepted_proposals)},
        )
        if not coordinated.accepted_proposals:
            await self._event(EventType.RUNTIME_PIPELINE_FINISHED, {"count": 0})
            return self._complete(PipelineResult(tuple(proposals), (), (), (), (), (), ()), strategy_errors)

        news = self.news_filter.evaluate(coordinated.accepted_proposals)
        await self._event(
            EventType.RUNTIME_PIPELINE_NEWS_COMPLETE,
            {"count": len(news.accepted_proposals)},
        )
        if not news.accepted_proposals:
            await self._event(EventType.RUNTIME_PIPELINE_FINISHED, {"count": 0})
            return self._complete(PipelineResult(
                tuple(proposals),
                tuple(coordinated.accepted_proposals),
                (),
                (),
                (),
                (),
                (),
            ), strategy_errors)

        adaptive = self.adaptive.evaluate(news.accepted_proposals)
        await self._event(
            EventType.RUNTIME_PIPELINE_ADAPTIVE_COMPLETE,
            {"count": len(adaptive.accepted_proposals)},
        )
        if not adaptive.accepted_proposals:
            await self._event(EventType.RUNTIME_PIPELINE_FINISHED, {"count": 0})
            return self._complete(PipelineResult(
                tuple(proposals),
                tuple(coordinated.accepted_proposals),
                tuple(news.accepted_proposals),
                (),
                (),
                (),
                (),
            ), strategy_errors)

        ai_ok = []
        risk_ok = []
        executions = []
        for proposal in adaptive.accepted_proposals:
            if await self._is_execution_on_cooldown(proposal):
                continue
            if await self._is_rejection_on_cooldown(proposal):
                continue

            context = await self.context_factory(None, proposal)
            decision = await self.ai.evaluate(proposal, context)
            if not decision.accepted:
                continue

            ai_ok.append((proposal, decision))
            await self._event(EventType.RUNTIME_PIPELINE_AI_COMPLETE, {"strategy": proposal.strategy_id})

            risk_inputs = self.risk_request_factory(proposal, decision, context)
            if hasattr(risk_inputs, "__await__"):
                risk_inputs = await risk_inputs
            request, account, policy = risk_inputs

            risk_decision = await self.risk.evaluate(request, account, policy, context.get("correlation_id"))
            if not risk_decision.approved:
                self._last_rejection[self._cooldown_key(proposal)] = datetime.now(UTC)
                continue

            risk_ok.append((proposal, decision, risk_decision))
            await self._event(EventType.RUNTIME_PIPELINE_RISK_COMPLETE, {"strategy": proposal.strategy_id})

            result = await self.execution.execute(
                self.execution_request_factory(proposal, decision, risk_decision, context)
            )
            executions.append(result)
            if str(result.status) in {"open", "pending"}:
                self._last_execution[self._cooldown_key(proposal)] = datetime.now(UTC)
            elif str(result.status) in {"rejected", "failed"}:
                self._last_rejection[self._cooldown_key(proposal)] = datetime.now(UTC)
            await self._event(
                EventType.RUNTIME_PIPELINE_EXECUTION_COMPLETE,
                {
                    "status": str(result.status),
                    "strategy": proposal.strategy_id,
                    "execution_id": getattr(result, "execution_id", None),
                },
            )

        await self._event(EventType.RUNTIME_PIPELINE_FINISHED, {"count": len(executions)})
        return self._complete(PipelineResult(
            tuple(proposals),
            tuple(coordinated.accepted_proposals),
            tuple(news.accepted_proposals),
            tuple(adaptive.accepted_proposals),
            tuple(ai_ok),
            tuple(risk_ok),
            tuple(executions),
        ), strategy_errors)

    def _complete(self, result, strategy_errors):
        self.last_run_at = datetime.now(UTC)
        self.last_result = result
        self.last_strategy_errors = tuple(strategy_errors)
        summary = (
            len(result.proposals),
            len(result.ai_approved),
            len(result.risk_approved),
            len(result.executions),
            len(strategy_errors),
            len(self.last_temporarily_paused),
        )
        if summary != self._last_logged_summary:
            self._logger.info(
                "Strategy cycle: setups=%d, ai_approved=%d, risk_approved=%d, "
                "executions=%d, errors=%d, paused=%d.",
                *summary,
            )
            self._last_logged_summary = summary
            self._last_scan_heartbeat = self.last_run_at
        elif (
            self._last_scan_heartbeat is None
            or self.last_run_at - self._last_scan_heartbeat >= self._scan_heartbeat_interval
        ):
            self._logger.info(
                "Strategy scanning active: plugins=%d, setups=%d, ai_approved=%d, "
                "risk_approved=%d, executions=%d, errors=%d, paused=%d.",
                len(self.plugins.enabled()),
                *summary,
            )
            self._last_scan_heartbeat = self.last_run_at
        return result

    async def execute_manual(self, proposal):
        """Run one operator-confirmed proposal through AI, risk, and execution gates."""
        context = await self.context_factory(None, proposal)
        decision = await self.ai.evaluate(proposal, context)
        if not decision.accepted:
            return {
                "status": "rejected",
                "stage": "ai",
                "explanation": decision.explanation,
                "confidence": decision.trade_confidence,
            }
        risk_inputs = self.risk_request_factory(proposal, decision, context)
        if hasattr(risk_inputs, "__await__"):
            risk_inputs = await risk_inputs
        request, account, policy = risk_inputs
        multiplier = Decimal(str(proposal.metadata.get("lot_multiplier", "1")))
        if multiplier != 1 and str(policy.sizing_mode) == "fixed_lot":
            policy = policy.model_copy(update={"fixed_lot": policy.fixed_lot * multiplier})
        risk_decision = await self.risk.evaluate(
            request, account, policy, context.get("correlation_id")
        )
        if not risk_decision.approved:
            rejection = {
                "status": "rejected",
                "stage": "risk",
                "explanation": risk_decision.explanation,
                "reasons": tuple(risk_decision.rejection_reasons),
            }
            rejection.update(self._manual_risk_details(request, account, policy))
            return rejection
        result = await self.execution.execute(
            self.execution_request_factory(proposal, decision, risk_decision, context)
        )
        return {
            "status": str(result.status),
            "stage": "execution",
            "explanation": result.explanation,
            "order_id": result.order_id,
            "position_id": result.position_id,
            "volume": str(result.fill.volume) if result.fill else str(risk_decision.approved_lot_size),
            "price": str(result.fill.price) if result.fill else str(proposal.entry_price),
            "stop_loss": str(risk_decision.validated_stop_loss),
            "take_profit": str(risk_decision.validated_take_profit),
        }

    @staticmethod
    def _manual_risk_details(request, account, policy) -> dict[str, str]:
        """Explain a fixed-lot rejection and calculate a broker-normalized safe lot."""
        symbol = request.symbol
        tick_size = symbol.tick_size
        tick_value = symbol.tick_value
        step = symbol.volume_step
        if not tick_size or not tick_value or not step:
            return {}
        distance = abs(request.entry_price - request.stop_loss)
        risk_per_lot = distance / tick_size * tick_value
        if risk_per_lot <= 0:
            return {}
        requested_lot = policy.fixed_lot
        requested_money = requested_lot * risk_per_lot
        requested_percent = requested_money / account.balance * Decimal("100")
        daily_remaining = max(
            Decimal("0"), policy.max_daily_risk_percent - account.daily_risk_used_percent
        )
        allowed_percent = min(policy.risk_per_trade_percent, daily_remaining)
        allowed_money = account.balance * allowed_percent / Decimal("100")
        safe_lot = (allowed_money / risk_per_lot / step).to_integral_value(rounding=ROUND_DOWN) * step
        if symbol.max_volume:
            safe_lot = min(safe_lot, symbol.max_volume)
        if symbol.min_volume and safe_lot < symbol.min_volume:
            safe_lot = Decimal("0")
        return {
            "requested_lot": str(requested_lot),
            "requested_risk_money": str(requested_money.quantize(Decimal("0.01"))),
            "requested_risk_percent": str(requested_percent.quantize(Decimal("0.01"))),
            "max_risk_money": str(allowed_money.quantize(Decimal("0.01"))),
            "max_risk_percent": str(allowed_percent.quantize(Decimal("0.01"))),
            "safe_lot": str(safe_lot),
        }

    async def _is_execution_on_cooldown(self, proposal) -> bool:
        key = self._cooldown_key(proposal)
        last_execution = self._last_execution.get(key)
        if not last_execution or datetime.now(UTC) - last_execution >= self._execution_cooldown:
            return False
        await self._event(
            "runtime.pipeline.execution_cooldown",
            {
                "strategy": proposal.strategy_id,
                "symbol": proposal.symbol,
                "direction": proposal.direction,
            },
        )
        return True

    async def _is_rejection_on_cooldown(self, proposal) -> bool:
        key = self._cooldown_key(proposal)
        last_rejection = self._last_rejection.get(key)
        if not last_rejection or datetime.now(UTC) - last_rejection >= self._rejection_cooldown:
            return False
        await self._event(
            "runtime.pipeline.rejection_cooldown",
            {
                "strategy": proposal.strategy_id,
                "symbol": proposal.symbol,
                "direction": proposal.direction,
            },
        )
        return True

    @staticmethod
    def _cooldown_key(proposal):
        return (proposal.strategy_id, proposal.symbol, proposal.direction.upper())

    async def _event(self, event_type, payload):
        await self.events.publish(
            DomainEvent(
                event_id=new_correlation_id(),
                event_type=event_type,
                occurred_at=datetime.now(UTC),
                correlation_id=new_correlation_id(),
                payload=payload,
            )
        )
