"""First broker plugin: discovery-focused MetaTrader 5 adapter."""

import hashlib
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from time import perf_counter
from typing import Any

from aurex.core.events import DomainEvent, EventType
from aurex.core.utilities.identifiers import new_correlation_id
from aurex.infrastructure.broker.gateway import MT5Gateway
from aurex.infrastructure.broker.models import (
    AccountCapabilities,
    BrokerCapabilityReport,
    ConnectionDiagnostics,
    SymbolCapabilities,
    TradingSession,
)
from aurex.infrastructure.broker.symbol_engine import UniversalSymbolEngine
from aurex.infrastructure.database import KnowledgeBaseRepository
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry


class MT5BrokerAdapter:
    """MT5 broker adapter that discovers capabilities without placing orders."""

    adapter_name = "metatrader5"

    def __init__(
        self, gateway: MT5Gateway, event_bus: EventBus, knowledge_base: KnowledgeBaseRepository,
        metrics: MetricsRegistry, symbol_engine: UniversalSymbolEngine | None = None,
    ) -> None:
        self._gateway = gateway
        self._event_bus = event_bus
        self._knowledge_base = knowledge_base
        self._metrics = metrics
        self._symbols = symbol_engine or UniversalSymbolEngine()
        self._connected = False

    async def connect(self) -> None:
        """Initialize MT5 and publish a connection event; never submit a trade."""
        started = perf_counter()
        if not self._gateway.initialize():
            self._metrics.increment("broker.connection_failed")
            raise ConnectionError(f"MT5 initialization failed: {self._gateway.last_error()}")
        self._connected = True
        self._metrics.gauge("broker.mt5.latency_ms", (perf_counter() - started) * 1000)

    async def connect_account(self, login: str, password: str, server: str) -> None:
        """Securely connect using credentials supplied by a SecretProvider-backed workflow."""
        if not self._gateway.initialize_account(int(login), password, server):
            raise ConnectionError(f"MT5 credential validation failed: {self._gateway.last_error()}")
        self._connected = True

    @property
    def is_connected(self) -> bool:
        """Expose adapter health to the execution safety gate."""
        return self._connected

    async def place_order(self, request: Any) -> dict[str, object]:
        """Translate normalized order request at the MT5 boundary only."""
        if not self._connected:
            return {"accepted": False, "message": "MT5 is disconnected"}
        symbol = request.symbol.broker_symbol
        tick = self._gateway.market_tick(symbol) or {}
        payload = {
            "symbol": symbol,
            "volume": float(request.risk_decision.approved_lot_size),
            "type": str(request.order_type),
            "price": float(self._execution_price(request, tick)),
            "comment": self._order_comment(request.request_id),
        }
        stop_loss, take_profit = self._broker_safe_stops(request, tick)
        payload["sl"] = float(stop_loss)
        payload["tp"] = float(take_profit)
        raw = dict(self._gateway.place_order(payload))
        # Gateways normalize accepted/order/position/fill fields; raw MT5 adaptation remains gateway-owned.
        return raw

    async def modify_position(self, position_id: str, stop_loss: Decimal | None, take_profit: Decimal | None) -> dict[str, object]:
        return dict(self._gateway.modify_position(position_id, stop_loss, take_profit))

    async def close_position(self, position_id: str, volume: Decimal | None = None) -> dict[str, object]:
        return dict(self._gateway.close_position(position_id, volume))

    async def cancel_order(self, order_id: str) -> dict[str, object]:
        return dict(self._gateway.cancel_order(order_id))

    async def positions(self, account_id: str) -> list[dict[str, object]]:
        self._ensure_live_connection()
        return [dict(item) for item in self._gateway.positions()]

    async def orders(self, account_id: str) -> list[dict[str, object]]:
        self._ensure_live_connection()
        return [dict(item) for item in self._gateway.orders()]

    async def history_deals(self, started_at: datetime) -> list[dict[str, object]]:
        self._ensure_live_connection()
        provider = getattr(self._gateway, "history_deals", None)
        return [] if provider is None else [dict(item) for item in provider(started_at)]

    async def probe_symbol(self, broker_symbol: str) -> dict[str, object]:
        """Select and quote one symbol without invoking any trade API."""
        self._ensure_live_connection()
        started = perf_counter()
        selected = bool(self._gateway.select_symbol(broker_symbol))
        tick = self._gateway.market_tick(broker_symbol) if selected else None
        return {
            "broker_symbol": broker_symbol,
            "selected": selected,
            "tick": dict(tick) if tick else None,
            "latency_ms": (perf_counter() - started) * 1000,
        }

    def _ensure_live_connection(self) -> None:
        """Fail closed when the terminal disappears after initial connect."""
        if not self._connected:
            raise ConnectionError("MT5 adapter is disconnected.")
        try:
            terminal = self._gateway.terminal_info()
        except Exception as error:
            self._connected = False
            raise ConnectionError("MT5 terminal health check failed.") from error
        if terminal is None:
            self._connected = False
            raise ConnectionError("MT5 terminal is no longer available.")

    async def disconnect(self) -> None:
        """Close MT5 gateway and publish an auditable disconnection event."""
        if not self._connected:
            return
        self._gateway.shutdown()
        self._connected = False
        await self._event_bus.publish(DomainEvent(
            event_id=new_correlation_id(), event_type=EventType.BROKER_DISCONNECTED,
            occurred_at=datetime.now(UTC), correlation_id=new_correlation_id(), payload={"adapter": self.adapter_name},
        ))

    async def inspect_capabilities(self) -> BrokerCapabilityReport:
        """Discover, normalize, validate, persist, and publish broker capabilities."""
        if not self._connected:
            raise ConnectionError("MT5 capability discovery requires an active connection.")
        started = perf_counter()
        terminal = self._require(self._gateway.terminal_info(), "terminal_info")
        account = self._require(self._gateway.account_info(), "account_info")
        symbols = [self._build_symbol(item) for item in self._gateway.symbols()]
        latency = (perf_counter() - started) * 1000
        report = BrokerCapabilityReport(
            report_id=new_correlation_id(), discovered_at=datetime.now(UTC),
            broker_name=str(account.get("company") or terminal.get("company") or "Unknown"),
            broker_server=str(account.get("server") or "Unknown"),
            broker_version=self._string(terminal.get("build")) or self._string(terminal.get("version")),
            connection=ConnectionDiagnostics(
                connected=True,
                latency_ms=latency,
                platform=self._string(terminal.get("name")) or "MetaTrader 5",
                platform_version=self._string(terminal.get("build")),
                trading_allowed=(bool(terminal["trade_allowed"]) if "trade_allowed" in terminal else None),
                expert_trading_allowed=(
                    not bool(terminal["tradeapi_disabled"])
                    if "tradeapi_disabled" in terminal
                    else None
                ),
            ),
            account=self._build_account(account), symbols=symbols,
        )
        self._metrics.gauge("broker.mt5.discovery_latency_ms", latency)
        self._metrics.gauge("broker.symbol_count", len(symbols))
        self._knowledge_base.upsert_knowledge("broker_capability_report", report.account.account_number,
            report.model_dump(mode="json"), report.discovered_at, report.account.account_number, report.report_id)
        await self._event_bus.publish(DomainEvent(
            event_id=report.report_id, event_type=EventType.BROKER_CONNECTED, occurred_at=report.discovered_at,
            correlation_id=new_correlation_id(), account_id=report.account.account_number,
            payload={"broker": report.broker_name, "server": report.broker_server, "symbol_count": len(symbols),
                     "capability_report_id": report.report_id},
        ))
        return report

    def _build_symbol(self, raw: dict[str, Any]) -> SymbolCapabilities:
        broker_symbol = str(raw.get("name", "")).strip()
        if not broker_symbol:
            raise ValueError("Broker returned a symbol without a name.")
        canonical = self._symbols.canonicalize(broker_symbol)
        asset_class = self._symbols.classify(canonical, raw)
        sessions = [TradingSession.model_validate(item) for item in self._gateway.symbol_sessions(broker_symbol)]
        return SymbolCapabilities(
            canonical_symbol=canonical, broker_symbol=broker_symbol, asset_class=asset_class,
            contract_size=self._decimal(raw.get("trade_contract_size")), tick_size=self._decimal(raw.get("trade_tick_size")),
            tick_value=self._decimal(raw.get("trade_tick_value")), digits=self._integer(raw.get("digits")),
            point=self._decimal(raw.get("point")), min_volume=self._decimal(raw.get("volume_min")),
            max_volume=self._decimal(raw.get("volume_max")), volume_step=self._decimal(raw.get("volume_step")),
            stops_level=self._integer(raw.get("trade_stops_level")), freeze_level=self._integer(raw.get("trade_freeze_level")),
            margin_initial=self._decimal(raw.get("margin_initial")), margin_maintenance=self._decimal(raw.get("margin_maintenance")),
            swap_long=self._decimal(raw.get("swap_long")), swap_short=self._decimal(raw.get("swap_short")),
            commission=self._decimal(raw.get("commission")), execution_mode=self._string(raw.get("trade_exemode")),
            trading_allowed=bool(raw.get("visible", True)) and int(raw.get("trade_mode", 1)) != 0,
            sessions=sessions, continuous_market=self._symbols.is_continuous(asset_class, sessions),
        )

    def _build_account(self, raw: dict[str, Any]) -> AccountCapabilities:
        position_mode = "hedging" if str(raw.get("margin_mode", "")).lower() == "hedging" else "netting"
        account_type = {0: "demo", 1: "contest", 2: "live"}.get(self._integer(raw.get("trade_mode")), "unknown")
        return AccountCapabilities(
            account_number=str(raw.get("login", "Unknown")), account_type=account_type,
            currency=str(raw.get("currency", "Unknown")), leverage=self._integer(raw.get("leverage")),
            margin_mode=self._string(raw.get("margin_mode")), position_mode=position_mode,
            balance=self._decimal(raw.get("balance")), equity=self._decimal(raw.get("equity")),
            free_margin=self._decimal(raw.get("margin_free")), margin_level=self._decimal(raw.get("margin_level")),
            credit=self._decimal(raw.get("credit")), trading_allowed=bool(raw.get("trade_allowed", False)),
            expert_trading_allowed=bool(raw.get("trade_expert", False)),
        )

    @staticmethod
    def _require(value: dict[str, Any] | None, name: str) -> dict[str, Any]:
        if value is None:
            raise ConnectionError(f"MT5 returned no {name} during capability discovery.")
        return dict(value)

    @staticmethod
    def _decimal(value: Any) -> Decimal | None:
        if value is None:
            return None
        try:
            return Decimal(str(value))
        except (InvalidOperation, ValueError):
            return None

    @staticmethod
    def _integer(value: Any) -> int | None:
        try:
            return None if value is None else int(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _string(value: Any) -> str | None:
        return None if value is None else str(value)

    @staticmethod
    def _order_comment(request_id: str) -> str:
        digest = hashlib.sha1(request_id.encode("utf-8")).hexdigest()[:10]
        return f"AUREX-{digest}"

    @staticmethod
    def _execution_price(request: Any, tick: dict[str, Any]) -> Decimal:
        order_type = str(request.order_type)
        if order_type == "buy":
            return Decimal(str(tick.get("ask") or request.requested_price))
        if order_type == "sell":
            return Decimal(str(tick.get("bid") or request.requested_price))
        return Decimal(str(request.requested_price))

    def _broker_safe_stops(self, request: Any, tick: dict[str, Any]) -> tuple[Decimal, Decimal]:
        price = self._execution_price(request, tick)
        point = request.symbol.point or request.symbol.tick_size or Decimal("0.01")
        step = request.symbol.tick_size or point
        spread = abs(Decimal(str(tick.get("ask") or price)) - Decimal(str(tick.get("bid") or price)))
        broker_minimum = Decimal(request.symbol.stops_level or 0) * point
        freeze_minimum = Decimal(request.symbol.freeze_level or 0) * point
        minimum_distance = max(broker_minimum, freeze_minimum, spread + point * Decimal(20), point * Decimal(100))
        stop_loss = Decimal(str(request.risk_decision.validated_stop_loss))
        take_profit = Decimal(str(request.risk_decision.validated_take_profit))
        buy = str(request.order_type) == "buy"
        if buy:
            stop_loss = min(stop_loss, price - minimum_distance)
            take_profit = max(take_profit, price + minimum_distance)
            stop_loss = self._align_price(stop_loss, step, ROUND_HALF_UP)
            take_profit = self._align_price(take_profit, step, ROUND_HALF_UP)
        else:
            stop_loss = max(stop_loss, price + minimum_distance)
            take_profit = min(take_profit, price - minimum_distance)
            stop_loss = self._align_price(stop_loss, step, ROUND_HALF_UP)
            take_profit = self._align_price(take_profit, step, ROUND_HALF_UP)
        return stop_loss, take_profit

    @staticmethod
    def _align_price(value: Decimal, step: Decimal, rounding) -> Decimal:
        return (value / step).to_integral_value(rounding=rounding) * step
