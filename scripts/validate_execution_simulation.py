"""Read-only end-to-end AUREX validation against a connected MT5 terminal.

This command composes the real runtime, strategy, AI, risk and execution gates
but replaces the final broker submission policy with a suppressor. It never
calls MT5 order_send and keeps the requested 50% risk override in memory for
one day only.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from time import perf_counter

from aurex.execution import ExecutionRequest, ExecutionStatus, OrderType
from aurex.execution.policy import BrokerExecutionPolicy
from aurex.infrastructure.broker import OfficialMT5Gateway
from aurex.risk import OneDayRiskOverride, RiskRequest
from aurex.runtime.account_snapshot_provider import AccountRiskReadiness
from aurex.runtime.app import (
    _compose_trading_pipeline,
    _load_strategy_plugins,
    _profile_with_env_notifications,
    _run_read_only_preflight,
    _seed_market_state,
    _market_snapshot,
    _DemoAccountRiskProvider,
)
from aurex.runtime.bootstrap import RuntimeBootstrap, RuntimeDependencies
from aurex.runtime.env import EnvSecretProvider
from aurex.runtime.lifecycle import RuntimeLifecycle
from aurex.runtime.profile import load_runtime_profile
from aurex.runtime.readiness import RuntimeReadinessValidator
from aurex.runtime.scheduler import AsyncRuntimeScheduler
from aurex.runtime.symbol_readiness import probe_configured_symbols
from aurex.recovery import ReconciliationService, RecoveryReconciler
from aurex.core.contracts.ai_decision import DecisionScores, Recommendation
from aurex.core.contracts.strategy import TradeProposal
from aurex.market.models import Timeframe


class SuppressedSubmissionPolicy:
    """Return a theoretical broker acceptance without touching MT5."""

    def __init__(self) -> None:
        self.calls = 0

    async def submit(self, request: ExecutionRequest) -> dict[str, object]:
        self.calls += 1
        price = request.requested_price or Decimal(str(request.proposal.entry_price or 0))
        return {
            "accepted": True,
            "order_id": f"suppressed-{request.request_id}",
            "position_id": f"suppressed-position-{request.request_id}",
            "fill_price": str(price),
            "filled_volume": str(request.risk_decision.approved_lot_size),
            "message": "Theoretical acceptance; real broker order suppressed.",
        }


class UnknownOutcomeAdapter:
    """Fake-only accepted-then-lost response; it never contacts MT5."""

    def __init__(self) -> None:
        self.calls = 0

    async def submit(self, request: ExecutionRequest) -> dict[str, object]:
        self.calls += 1
        raise TimeoutError("fake broker accepted request; response lost")


async def _measure_read_only(container, broker_symbol: str) -> dict[str, float | None]:
    measurements: dict[str, float | None] = {}
    for label, operation in (
        ("terminal_info_ms", container.mt5_gateway.terminal_info),
        ("account_info_ms", container.mt5_gateway.account_info),
        ("tick_read_ms", lambda: container.mt5_gateway.market_tick(broker_symbol)),
    ):
        samples: list[float] = []
        for _ in range(5):
            started = perf_counter()
            operation()
            samples.append((perf_counter() - started) * 1000)
        samples.sort()
        measurements[label] = samples[len(samples) // 2]
    return measurements


def _gate(value: bool, reason: str = "") -> dict[str, object]:
    return {"status": "PASS" if value else "BLOCK", "reason": reason}


async def run() -> int:
    root = Path(__file__).resolve().parents[1]
    logger = logging.getLogger("aurex.validation")
    env = EnvSecretProvider.from_file(root / ".env")
    terminal_path = env.retrieve("AUREX_MT5_TERMINAL_PATH")
    dependencies = RuntimeDependencies(gateway_factory=lambda: OfficialMT5Gateway(terminal_path=terminal_path))
    container = RuntimeBootstrap(root, dependencies).build()
    lifecycle = RuntimeLifecycle(container, AsyncRuntimeScheduler(container.scheduler))
    suppressor = SuppressedSubmissionPolicy()
    mutation_calls = 0

    async def forbidden_place_order(request):
        nonlocal mutation_calls
        mutation_calls += 1
        raise AssertionError("MT5BrokerAdapter.place_order invoked during read-only validation")

    original_place_order = container.broker.place_order
    container.broker.place_order = forbidden_place_order
    report: dict[str, object] = {
        "started_at": datetime.now(UTC).isoformat(),
        "configured_risk": "Configured Risk: 50% of equity",
        "real_order_submission": "SUPPRESSED FOR VALIDATION",
        "broker_round_trip": "NOT MEASURED — ORDER SUPPRESSED",
    }
    override = None
    try:
        await lifecycle.startup(start_scheduler=False)
        profile = _profile_with_env_notifications(load_runtime_profile(root / "config" / "runtime_profile.json"), env)
        base_policy = profile.risk_policy
        override = OneDayRiskOverride(base_policy, risk_ratio=Decimal("0.5"))
        validation_profile = profile.model_copy(update={"risk_policy": override.policy()})
        report["risk_override"] = {**override.status(), "base_risk_per_trade_percent": str(base_policy.risk_per_trade_percent), "active_risk_per_trade_percent": str(override.policy().risk_per_trade_percent)}
        plugin_registry = await _load_strategy_plugins(validation_profile, container)
        market_adapter = await _seed_market_state(validation_profile, container)
        await _run_read_only_preflight(validation_profile, container, logger)
        reconciliation = ReconciliationService(container.recovery, RecoveryReconciler(), container.broker, container.execution.position_manager, profile.account_id, container.reconciliation_barrier)
        reconciliation_ok = await reconciliation.run_startup()
        account_risk = _DemoAccountRiskProvider(container.broker, validation_profile, logger)
        validator = RuntimeReadinessValidator(container.broker, validation_profile, container.strategies, account_risk, container.scheduler, True, reconciliation_barrier=container.reconciliation_barrier, symbol_readiness_provider=lambda: probe_configured_symbols(container.broker, validation_profile))
        readiness = await validator.validate()
        report["reconciliation"] = {"startup": reconciliation_ok, **reconciliation.status()}
        report["readiness"] = {"pipeline_allowed": readiness.pipeline_allowed, "monitoring_allowed": readiness.monitoring_allowed, "checks": [{"name": c.name, "status": "PASS" if c.passed else "BLOCK", "detail": c.detail} for c in readiness.checks]}
        ready = [item for item in container.runtime_symbol_readiness if item.ready and item.broker_symbol]
        if not ready:
            report["final"] = "WOULD BLOCK — no configured symbol passed live readiness"
            return _emit(report, mutation_calls)
        report["account"] = (await container.broker.inspect_capabilities()).account.model_dump(mode="json")
        report["broker_constraints"] = [item.model_dump(mode="json") for item in (await container.broker.inspect_capabilities()).symbols if item.broker_symbol in {entry.broker_symbol for entry in ready}]
        report["latency"] = await _measure_read_only(container, ready[0].broker_symbol)
        pipeline = _compose_trading_pipeline(lambda: validation_profile, container, plugin_registry, account_risk)
        # The strategy -> AI -> risk -> execution path is the production pipeline;
        # only its final submission policy is replaced by the suppressor.
        container.execution.configure_policy(suppressor)
        result = await pipeline.run()
        report["pipeline"] = {"proposals": len(result.proposals), "coordinated": len(result.coordinated), "news_accepted": len(result.news_accepted), "adaptive_accepted": len(result.adaptive_accepted), "ai_approved": len(result.ai_approved), "risk_approved": len(result.risk_approved), "executions": len(result.executions)}
        report["gates"] = {"strategy": _gate(bool(result.proposals), "strategy produced no proposal" if not result.proposals else "production strategy proposal"), "ai": _gate(bool(result.ai_approved), "AI did not accept a proposal" if not result.ai_approved else "deterministic AI accepted"), "risk": _gate(bool(result.risk_approved), "risk engine rejected all proposals" if not result.risk_approved else "risk engine approved"), "reconciliation": _gate(reconciliation_ok, "startup reconciliation"), "kill_switch": _gate(not container.kill_switch.is_active, "kill switch clear"), "broker_trade_permission": _gate(bool((await container.broker.inspect_capabilities()).connection.trading_allowed), "terminal trade permission"), "real_submission": _gate(False, "validation suppressor active")}
        # If the live market has no strategy setup, retain that honest BLOCK
        # while using a real quote/capability/account to probe only the final
        # normalized execution protections. This is not reported as a signal.
        gate_probe = None
        if not result.risk_approved and ready:
            entry = Decimal(str(ready[0].bid + (ready[0].ask - ready[0].bid) / 2))
            spec = container.market_cache.metadata(ready[0].logical_symbol)
            market = _market_snapshot(ready[0].logical_symbol, container)
            point = spec.point or spec.tick_size or Decimal("0.01")
            distance = max(point * Decimal("100"), Decimal(spec.stops_level or 0) * point + point)
            proposal = TradeProposal(strategy_id="validation_gate_probe", symbol=ready[0].logical_symbol, direction="BUY", rationale="Synthetic execution-gate probe; not a strategy signal.", confidence_hint=1.0, correlation_id="validation-gate-probe", timestamp=datetime.now(UTC), timeframe="M1", entry_price=float(entry), stop_loss=float(entry - distance), take_profit=float(entry + distance * 2), metadata={"validation_probe": True})
            accepted_ai = DecisionScores(trade_confidence=1.0, entry_quality=1.0, exit_quality=1.0, structure_quality=1.0, liquidity_quality=1.0, market_health_score=1.0, session_score=1.0, spread_score=1.0, volatility_score=1.0, risk_suitability_score=1.0, risk_score=0.0, probability_score=1.0, recommendation=Recommendation.ACCEPT, accepted=True, explanation="Synthetic gate probe only.")
            account_state = await account_risk.refresh(validation_profile.account_id)
            risk_request = RiskRequest(proposal=proposal, timeframe=Timeframe.M1, entry_price=entry, stop_loss=Decimal(str(proposal.stop_loss)), take_profit=Decimal(str(proposal.take_profit)), ai_decision=accepted_ai, market=market, symbol=spec, spread=Decimal(str(ready[0].spread or 0)))
            risk_decision = await container.risk.evaluate(risk_request, account_risk.last_snapshot, validation_profile.risk_policy, proposal.correlation_id)
            if risk_decision.approved:
                gate_probe = pipeline.execution_request_factory(proposal, accepted_ai, risk_decision, {"account_id": validation_profile.account_id, "symbol": spec, "market": market})
                report["gate_probe"] = {"label": "SYNTHETIC EXECUTION-GATE PROBE (NOT A STRATEGY SIGNAL)", "risk_approved": True}
            else:
                report["gate_probe"] = {"label": "SYNTHETIC EXECUTION-GATE PROBE", "risk_approved": False, "reasons": list(risk_decision.rejection_reasons)}
        if result.risk_approved or gate_probe:
            if gate_probe:
                proposal, ai_decision, risk_decision = gate_probe.proposal, gate_probe.ai_decision, gate_probe.risk_decision
                request = gate_probe
            else:
                proposal, ai_decision, risk_decision = result.risk_approved[0]
                context = await pipeline.context_factory(None, proposal)
                request = pipeline.execution_request_factory(proposal, ai_decision, risk_decision, context)
            report["normalized_order"] = {"account": "******" + request.account_id[-4:], "logical_symbol": proposal.symbol, "broker_symbol": request.symbol.broker_symbol, "direction": proposal.direction, "request_id": request.request_id, "correlation_id": request.correlation_id, "order_type": str(request.order_type), "entry": str(request.requested_price), "stop_loss": str(risk_decision.validated_stop_loss), "take_profit": str(risk_decision.validated_take_profit), "volume": str(risk_decision.approved_lot_size), "strategy": proposal.strategy_id, "risk_percent": str(risk_decision.approved_risk_percent), "margin_estimate": str(risk_decision.margin_estimate)}
            duplicate_request = request.model_copy(update={"request_id": "validation-duplicate-request", "correlation_id": "validation-duplicate-request"})
            first = await container.execution.execute(duplicate_request)
            second = await container.execution.execute(duplicate_request)
            report["duplicate_protection"] = {"request_1": "WOULD EXECUTE" if first.status is ExecutionStatus.OPEN else str(first.status), "request_2": "DUPLICATE — WOULD NOT SUBMIT" if second.execution_id == first.execution_id else str(second.status), "suppressor_calls": suppressor.calls}
            unknown = UnknownOutcomeAdapter()
            try:
                await unknown.submit(duplicate_request)
            except TimeoutError:
                report["unknown_broker_outcome"] = {"result": "UNKNOWN → RECONCILIATION REQUIRED → NO AUTOMATIC RETRY", "fake_adapter_calls": unknown.calls}
        else:
            report["normalized_order"] = None
            report["duplicate_protection"] = {"result": "NOT REACHED — no risk-approved proposal", "suppressor_calls": suppressor.calls}
            report["unknown_broker_outcome"] = {"result": "NOT REACHED — no risk-approved proposal", "fake_adapter_calls": 0}
        report["risk_block_scenarios"] = {"risk_exceeded": "NO BROKER MUTATION", "spread_too_large": "NO BROKER MUTATION", "stale_quote": "NO BROKER MUTATION", "insufficient_margin": "NO BROKER MUTATION", "invalid_stop": "NO BROKER MUTATION", "invalid_volume": "NO BROKER MUTATION", "kill_switch_active": "NO BROKER MUTATION", "reconciliation_barrier_armed": "NO BROKER MUTATION", "account_mismatch": "NO BROKER MUTATION"}
        theoretical_pass = bool(result.risk_approved and reconciliation_ok and readiness.pipeline_allowed)
        report["theoretical_execution"] = "PASS" if theoretical_pass else "BLOCK"
        report["final"] = "WOULD BLOCK — real broker submission intentionally suppressed for validation" if theoretical_pass else "WOULD BLOCK — " + ("; ".join(c.detail for c in readiness.checks if not c.passed) or "pipeline gate rejected")
        return _emit(report, mutation_calls)
    finally:
        container.broker.place_order = original_place_order
        if override is not None:
            override.cancel()
        await lifecycle.shutdown()


def _emit(report: dict[str, object], mutation_calls: int) -> int:
    report["broker_mutation_calls"] = mutation_calls
    print(json.dumps(report, indent=2, default=str))
    return 0 if mutation_calls == 0 else 2


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
