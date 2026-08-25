"""Dependency-injected runtime readiness gate; never calls MT5 directly."""
from dataclasses import dataclass
from collections.abc import Callable, Mapping
from inspect import isawaitable
from typing import Protocol

from aurex.runtime.account_snapshot_provider import AccountRiskStateProvider
from aurex.runtime.profile import RuntimeProfileConfiguration


@dataclass(frozen=True)
class ReadinessCheck:
    name: str
    passed: bool
    detail: str
    mandatory: bool = True


@dataclass(frozen=True)
class SymbolReadiness:
    """Read-only readiness facts for one configured logical instrument."""

    logical_symbol: str
    broker_symbol: str | None
    ready: bool
    detail: str
    bid: float | None = None
    ask: float | None = None
    spread: float | None = None
    quote_age_ms: float | None = None

@dataclass(frozen=True)
class RuntimeReadinessReport:
    checks: tuple[ReadinessCheck, ...]
    monitoring_allowed: bool
    pipeline_allowed: bool
    symbol_readiness: tuple[SymbolReadiness, ...] = ()
    ready_symbols: tuple[str, ...] = ()
    def render(self) -> str:
        lines = ["AUREX Runtime Readiness Report"]
        lines.extend(f"[{'PASS' if c.passed else 'FAIL'}] {c.name}: {c.detail}" for c in self.checks)
        if self.symbol_readiness:
            lines.append("Symbols: " + ", ".join(
                f"{item.logical_symbol}={'READY' if item.ready else 'BLOCKED'}"
                for item in self.symbol_readiness
            ))
        lines.append("AUREX Runtime Ready" if self.pipeline_allowed else "AUREX Runtime Monitoring Mode")
        return "\n".join(lines)

class StrategyPluginInspector(Protocol):
    def enabled(self) -> tuple[object, ...]: ...

class RuntimeReadinessValidator:
    """Validates public runtime state before pipeline handler registration."""
    def __init__(self, broker, profile: RuntimeProfileConfiguration | None, strategies: StrategyPluginInspector,
                 account_risk: AccountRiskStateProvider | None, scheduler, context_ready: bool,
                 reconciliation_barrier=None, symbol_readiness_provider: Callable[[], object] | None = None) -> None:
        self._broker, self._profile, self._strategies = broker, profile, strategies
        self._account_risk, self._scheduler, self._context_ready = account_risk, scheduler, context_ready
        self._reconciliation_barrier = reconciliation_barrier
        self._symbol_readiness_provider = symbol_readiness_provider

    async def validate(self) -> RuntimeReadinessReport:
        checks: list[ReadinessCheck] = []
        connected = bool(getattr(self._broker, "is_connected", False))
        checks.append(ReadinessCheck("MT5 terminal connected", connected, "Broker adapter connected" if connected else "Broker adapter disconnected"))
        report = None
        if connected:
            try:
                report = await self._broker.inspect_capabilities()
                checks.append(ReadinessCheck("Broker logged in", bool(report.account.account_number), "Broker account discovered"))
            except Exception as error:
                checks.append(ReadinessCheck("Broker logged in", False, str(error)))
        else:
            checks.append(ReadinessCheck("Broker logged in", False, "Connection unavailable"))
        profile_ok = self._profile is not None
        checks.append(ReadinessCheck("Runtime profile valid", profile_ok, "Validated profile loaded" if profile_ok else "Profile missing or invalid"))
        if profile_ok and report:
            account_matches = self._matches(self._profile.account_id, report.account.account_number, "CURRENT_MT5_ACCOUNT")
            broker_matches = self._matches(self._profile.broker, report.broker_name, "CURRENT_MT5_BROKER")
            server_matches = self._matches(self._profile.server, report.broker_server, "CURRENT_MT5_SERVER")
            checks.append(ReadinessCheck("Account ID matches broker login", account_matches, "Profile resolves to current MT5 account" if account_matches else "Profile account does not match broker login"))
            checks.append(ReadinessCheck("Broker/server matches runtime profile", broker_matches and server_matches, "Profile resolves to current MT5 broker/server" if broker_matches and server_matches else f"broker={report.broker_name}, server={report.broker_server}"))
            mode = self._profile.runtime_mode
            if mode in {"demo", "live", "production"}:
                expected_types = {"demo", "contest"} if mode == "demo" else {"live"}
                account_type = str(report.account.account_type or "unknown")
                checks.append(
                    ReadinessCheck(
                        "Account type matches runtime mode",
                        account_type in expected_types,
                        f"account_type={account_type}, expected={','.join(sorted(expected_types))}",
                    )
                )
                account_trade_allowed = bool(report.account.trading_allowed)
                account_expert_allowed = bool(report.account.expert_trading_allowed)
                terminal_trade_allowed = getattr(report.connection, "trading_allowed", None)
                terminal_expert_allowed = getattr(report.connection, "expert_trading_allowed", None)
                checks.append(
                    ReadinessCheck(
                        "Account trade permission",
                        account_trade_allowed,
                        "Account trading enabled" if account_trade_allowed else "Account trading disabled",
                    )
                )
                checks.append(
                    ReadinessCheck(
                        "Account expert-trading permission",
                        account_expert_allowed,
                        "Expert trading enabled" if account_expert_allowed else "Expert trading disabled",
                    )
                )
                checks.append(
                    ReadinessCheck(
                        "Terminal trade permission",
                        terminal_trade_allowed is True,
                        "Terminal trading enabled" if terminal_trade_allowed is True else "Terminal trading disabled or unavailable",
                    )
                )
                checks.append(
                    ReadinessCheck(
                        "Terminal expert-trading permission",
                        terminal_expert_allowed is True,
                        "Terminal expert trading enabled" if terminal_expert_allowed is True else "Terminal expert trading disabled or unavailable",
                    )
                )
            discovered = {x.canonical_symbol: x for x in report.symbols}
            symbol_status = await self._resolve_symbol_readiness(report, discovered)
            for item in symbol_status:
                checks.append(ReadinessCheck(
                    f"Symbol {item.logical_symbol}", item.ready, item.detail, mandatory=False
                ))
            if self._profile.enabled_symbols:
                checks.append(ReadinessCheck(
                    "At least one enabled symbol ready",
                    bool(symbol_status and any(item.ready for item in symbol_status)),
                    "At least one configured symbol is visible, tradable, and quoted"
                    if any(item.ready for item in symbol_status)
                    else "No configured symbol is currently ready for market data",
                ))
        elif profile_ok:
            checks.extend((ReadinessCheck("Account ID matches broker login", False, "Broker report unavailable"), ReadinessCheck("Broker/server matches runtime profile", False, "Broker report unavailable")))
            symbol_status = tuple(SymbolReadiness(symbol, None, False, "Broker report unavailable") for symbol in self._profile.enabled_symbols)
        else:
            symbol_status = ()
        strategies = self._strategies.enabled()
        checks.append(ReadinessCheck("Strategy plugins loaded", bool(strategies), f"{len(strategies)} enabled strategy plugin(s)"))
        if self._account_risk and profile_ok:
            state = await self._account_risk.readiness(self._profile.account_id)
            checks.append(ReadinessCheck("AccountRiskStateProvider READY", state.ready, state.explanation or "Complete account snapshot"))
            checks.append(ReadinessCheck("HistoricalRiskStateSource connected", state.ready, "Historical state available" if state.ready else ", ".join(state.missing_fields)))
        else:
            checks.extend((ReadinessCheck("AccountRiskStateProvider READY", False, "Provider/profile unavailable"), ReadinessCheck("HistoricalRiskStateSource connected", False, "Provider/profile unavailable")))
        checks.append(ReadinessCheck("RuntimeContextProvider READY", self._context_ready, "Context provider configured" if self._context_ready else "Context provider unavailable"))
        checks.append(ReadinessCheck("Scheduler initialized", self._scheduler is not None, "Scheduler available" if self._scheduler else "Scheduler unavailable"))
        barrier = self._reconciliation_barrier
        barrier_cleared = barrier is None or bool(getattr(barrier, "cleared", False))
        barrier_detail = "Reconciliation barrier cleared" if barrier_cleared else str(
            getattr(barrier, "failure_reason", "Reconciliation has not passed.")
        )
        checks.append(ReadinessCheck("Reconciliation barrier", barrier_cleared, barrier_detail))
        mode = self._profile.runtime_mode if profile_ok else "unknown"
        checks.append(ReadinessCheck("Dry-run/live mode", mode in {"paper", "demo", "live", "production"}, mode))
        pipeline = all(c.passed for c in checks if c.mandatory)
        ready_symbols = tuple(item.logical_symbol for item in symbol_status if item.ready)
        return RuntimeReadinessReport(tuple(checks), monitoring_allowed=connected or self._scheduler is not None,
                                      pipeline_allowed=pipeline, symbol_readiness=tuple(symbol_status),
                                      ready_symbols=ready_symbols)

    async def _resolve_symbol_readiness(self, report, discovered: Mapping[str, object]) -> tuple[SymbolReadiness, ...]:
        if self._symbol_readiness_provider is not None:
            try:
                value = self._symbol_readiness_provider()
                if isawaitable(value):
                    value = await value
                if value is not None:
                    return tuple(value)
            except Exception as error:
                return tuple(SymbolReadiness(symbol, None, False, f"Symbol probe failed: {error}") for symbol in self._profile.enabled_symbols)
        values = []
        for symbol in self._profile.enabled_symbols:
            settings = self._profile.symbol_configuration.get(symbol, {})
            configured = settings.get("broker_symbol")
            spec = discovered.get(symbol)
            if configured:
                spec = next((item for item in report.symbols if item.broker_symbol == configured), None)
            if spec is None:
                values.append(SymbolReadiness(symbol, str(configured) if configured else None, False, "Missing or hidden broker symbol"))
            else:
                values.append(SymbolReadiness(symbol, spec.broker_symbol, bool(spec.trading_allowed),
                                              "Visible and tradable" if spec.trading_allowed else "Symbol is not tradable"))
        return tuple(values)

    @staticmethod
    def _matches(profile_value: str, broker_value: str, sentinel: str) -> bool:
        return profile_value == sentinel or profile_value == broker_value
