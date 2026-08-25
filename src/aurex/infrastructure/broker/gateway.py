"""MT5 gateway boundary; production package import is delayed until use."""

from collections.abc import Mapping
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class MT5Gateway(Protocol):
    """Minimal MT5 terminal boundary, easily replaced by a deterministic fake."""

    def initialize(self) -> bool: ...
    def initialize_account(self, login: int, password: str, server: str) -> bool: ...
    def shutdown(self) -> None: ...
    def terminal_info(self) -> Mapping[str, Any] | None: ...
    def account_info(self) -> Mapping[str, Any] | None: ...
    def symbols(self) -> list[Mapping[str, Any]]: ...
    def symbol_sessions(self, symbol: str) -> list[Mapping[str, Any]]: ...
    def market_tick(self, symbol: str) -> Mapping[str, Any] | None: ...
    def select_symbol(self, symbol: str) -> bool: ...
    def market_rates(self, symbol: str, timeframe: str, count: int) -> list[Mapping[str, Any]]: ...
    def last_error(self) -> str: ...
    def place_order(self, request: dict[str, Any]) -> Mapping[str, Any]: ...
    def modify_position(self, position_id: str, stop_loss: Decimal | None, take_profit: Decimal | None) -> Mapping[str, Any]: ...
    def close_position(self, position_id: str, volume: Decimal | None) -> Mapping[str, Any]: ...
    def cancel_order(self, order_id: str) -> Mapping[str, Any]: ...
    def positions(self) -> list[Mapping[str, Any]]: ...
    def orders(self) -> list[Mapping[str, Any]]: ...
    def history_deals(self, started_at: datetime) -> list[Mapping[str, Any]]: ...


class OfficialMT5Gateway:
    """Thin lazy wrapper around the optional official MetaTrader5 package."""

    DEFAULT_TIMEOUT_MS = 120_000

    def __init__(
        self,
        terminal_path: str | Path | None = None,
        *,
        login: int | None = None,
        password: str | None = None,
        server: str | None = None,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
    ) -> None:
        try:
            import MetaTrader5 as mt5  # type: ignore[import-not-found]
        except ImportError as error:
            raise RuntimeError("Install AUREX with the 'mt5' optional dependency on the Windows VPS.") from error
        self._mt5 = mt5
        self._terminal_path = Path(terminal_path) if terminal_path else None
        self._login = login
        self._password = password
        self._server = server
        self._timeout_ms = timeout_ms

    @staticmethod
    def _mapping(value: Any) -> Mapping[str, Any] | None:
        if value is None:
            return None
        dtype = getattr(value, "dtype", None)
        names = getattr(dtype, "names", None)
        if names:
            return {name: value[name].item() if hasattr(value[name], "item") else value[name] for name in names}
        return value._asdict() if hasattr(value, "_asdict") else dict(value)

    def initialize(self) -> bool:
        values: dict[str, Any] = {"timeout": self._timeout_ms}
        if self._terminal_path is not None:
            values["path"] = str(self._terminal_path)
        if self._login is not None and self._password and self._server:
            values.update(login=self._login, password=self._password, server=self._server)
        return bool(self._mt5.initialize(**values))

    def initialize_account(self, login: int, password: str, server: str) -> bool:
        values = {"login": login, "password": password, "server": server, "timeout": self._timeout_ms}
        if self._terminal_path is not None:
            values["path"] = str(self._terminal_path)
        return bool(self._mt5.initialize(**values))

    def shutdown(self) -> None:
        self._mt5.shutdown()

    def terminal_info(self) -> Mapping[str, Any] | None:
        return self._mapping(self._mt5.terminal_info())

    def account_info(self) -> Mapping[str, Any] | None:
        return self._mapping(self._mt5.account_info())

    def symbols(self) -> list[Mapping[str, Any]]:
        return [self._mapping(item) or {} for item in (self._mt5.symbols_get() or [])]

    def symbol_sessions(self, symbol: str) -> list[Mapping[str, Any]]:
        # Session API normalization is terminal/build dependent; unsupported calls yield no schedule.
        return []

    def market_tick(self, symbol: str) -> Mapping[str, Any] | None:
        """Return a terminal quote as a normalized mapping within MT5 infrastructure."""
        return self._mapping(self._mt5.symbol_info_tick(symbol))

    def select_symbol(self, symbol: str) -> bool:
        """Enable one discovered symbol for quote/history access without changing accounts."""
        return bool(self._mt5.symbol_select(symbol, True))

    def market_rates(self, symbol: str, timeframe: str, count: int) -> list[Mapping[str, Any]]:
        """Return terminal OHLCV records without exposing MetaTrader5 outside this gateway."""
        timeframe_constant = getattr(self._mt5, f"TIMEFRAME_{timeframe}")
        rates = self._mt5.copy_rates_from_pos(symbol, timeframe_constant, 0, count)
        if rates is None:
            return []
        return [self._mapping(item) or {} for item in rates]

    def place_order(self, request: dict[str, Any]) -> Mapping[str, Any]:
        order_types = {"buy": self._mt5.ORDER_TYPE_BUY, "sell": self._mt5.ORDER_TYPE_SELL,
                       "buy_limit": self._mt5.ORDER_TYPE_BUY_LIMIT, "sell_limit": self._mt5.ORDER_TYPE_SELL_LIMIT,
                       "buy_stop": self._mt5.ORDER_TYPE_BUY_STOP, "sell_stop": self._mt5.ORDER_TYPE_SELL_STOP}
        pending = request.get("type") in {"buy_limit", "sell_limit", "buy_stop", "sell_stop"}
        payload = dict(request)
        payload["type"] = order_types[str(request["type"])]
        payload["action"] = self._mt5.TRADE_ACTION_PENDING if pending else self._mt5.TRADE_ACTION_DEAL
        # MT5 order_send requires these fields for a market deal; fill safe defaults
        # while preserving any caller-supplied values. Missing deviation/type_filling
        # is a common cause of retcode 10018 "Invalid request".
        payload.setdefault("deviation", 20)
        payload.setdefault("magic", 0)
        payload.setdefault("type_time", self._mt5.ORDER_TIME_GTC)
        payload.setdefault("type_filling", self._mt5.ORDER_FILLING_RETURN if pending else self._mt5.ORDER_FILLING_IOC)
        result = self._mapping(self._mt5.order_send(payload)) or {}
        accepted = result.get("retcode") in {getattr(self._mt5, "TRADE_RETCODE_DONE", -1), getattr(self._mt5, "TRADE_RETCODE_PLACED", -2)}
        return {"accepted": accepted, "order_id": result.get("order"), "position_id": result.get("order") or result.get("deal"), "deal_id": result.get("deal"), "fill_price": result.get("price"), "filled_volume": result.get("volume"), "message": result.get("comment", self.last_error()), **result}

    def modify_position(self, position_id: str, stop_loss: Decimal | None, take_profit: Decimal | None) -> Mapping[str, Any]:
        result = self._mt5.order_send({"action": self._mt5.TRADE_ACTION_SLTP, "position": int(position_id), "sl": float(stop_loss or 0), "tp": float(take_profit or 0)})
        return self._mapping(result) or {"accepted": False, "message": self.last_error()}

    def close_position(self, position_id: str, volume: Decimal | None) -> Mapping[str, Any]:
        positions = self._mt5.positions_get(ticket=int(position_id)) or []
        if not positions:
            return {"accepted": False, "message": "Position was not found."}
        position = positions[0]
        close_type = self._mt5.ORDER_TYPE_SELL if position.type == self._mt5.POSITION_TYPE_BUY else self._mt5.ORDER_TYPE_BUY
        tick = self._mt5.symbol_info_tick(position.symbol)
        price = tick.bid if close_type == self._mt5.ORDER_TYPE_SELL else tick.ask
        result = self._mapping(self._mt5.order_send({"action": self._mt5.TRADE_ACTION_DEAL, "position": int(position_id), "symbol": position.symbol, "volume": float(volume or position.volume), "type": close_type, "price": price, "deviation": 20})) or {}
        accepted = result.get("retcode") == getattr(self._mt5, "TRADE_RETCODE_DONE", -1)
        return {"accepted": accepted, "message": result.get("comment", self.last_error()), **result}

    def cancel_order(self, order_id: str) -> Mapping[str, Any]:
        result = self._mt5.order_send({"action": self._mt5.TRADE_ACTION_REMOVE, "order": int(order_id)})
        return self._mapping(result) or {"accepted": False, "message": self.last_error()}

    def positions(self) -> list[Mapping[str, Any]]:
        return [self._mapping(item) or {} for item in (self._mt5.positions_get() or [])]

    def orders(self) -> list[Mapping[str, Any]]:
        return [self._mapping(item) or {} for item in (self._mt5.orders_get() or [])]

    def history_deals(self, started_at: datetime) -> list[Mapping[str, Any]]:
        now = datetime.now(started_at.tzinfo)
        safe_start = min(started_at, now - timedelta(minutes=1))
        # Some MT5 brokers expose server-local epoch values several hours ahead of UTC.
        # A bounded future end captures those deals without opening an unbounded query.
        safe_end = now + timedelta(days=1)
        return [
            self._mapping(item) or {}
            for item in (self._mt5.history_deals_get(safe_start, safe_end) or [])
        ]

    def last_error(self) -> str:
        return str(self._mt5.last_error())
