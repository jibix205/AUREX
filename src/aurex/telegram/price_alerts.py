"""Persistent broker-price alerts for authorized Telegram chats."""

from __future__ import annotations

import html
import json
import logging
from datetime import UTC, datetime
from decimal import Decimal


class TelegramPriceAlertService:
    def __init__(self, analyzer, states, transport, logger=None) -> None:
        self.analyzer = analyzer
        self.states = states
        self.transport = transport
        self.logger = logger or logging.getLogger("aurex.telegram.price_alerts")

    async def create(self, chat_id: str, symbol: str, target: str) -> str:
        target_price = Decimal(target)
        if target_price <= 0:
            raise ValueError("The alert target must be above zero.")
        capability, tick = await self.analyzer.quote(symbol)
        current = (tick.bid + tick.ask) / Decimal(2)
        direction = "at or above" if target_price > current else "at or below"
        state = self.states.get(chat_id)
        alerts = self._load(state)
        alert = {
            "id": f"{chat_id}:{capability.canonical_symbol}:{datetime.now(UTC).timestamp()}",
            "symbol": capability.canonical_symbol,
            "broker_symbol": capability.broker_symbol,
            "target": str(target_price),
            "direction": direction,
            "created_at": datetime.now(UTC).isoformat(),
        }
        alerts.append(alert)
        state.context["price_alerts"] = json.dumps(alerts[-20:])
        self.states.save(state)
        return (
            f"Alert created for {capability.canonical_symbol} {direction} {target_price}. "
            f"Current MT5 mid price: {current}."
        )

    async def check(self) -> None:
        quotes = {}
        for state in self.states.all():
            alerts = self._load(state)
            if not alerts:
                continue
            remaining = []
            for alert in alerts:
                try:
                    symbol = str(alert["symbol"])
                    if symbol not in quotes:
                        _, tick = await self.analyzer.quote(symbol)
                        quotes[symbol] = (tick.bid + tick.ask) / Decimal(2)
                    current = quotes[symbol]
                    target = Decimal(str(alert["target"]))
                    reached = current >= target if alert["direction"] == "at or above" else current <= target
                    if not reached:
                        remaining.append(alert)
                        continue
                    await self.transport.send_message(
                        state.chat_id,
                        "<b>AUREX | Price Alert Triggered</b>\n\n"
                        f"<b>Market:</b> {html.escape(symbol)}\n"
                        f"<b>Target:</b> {html.escape(str(target))}\n"
                        f"<b>Current MT5 price:</b> {html.escape(str(current))}\n"
                        f"<b>Triggered:</b> {datetime.now(UTC):%Y-%m-%d %H:%M:%S UTC}",
                        parse_mode="HTML",
                    )
                except (ConnectionError, KeyError, LookupError, RuntimeError, ValueError) as error:
                    self.logger.warning("Price alert check deferred: %s", type(error).__name__)
                    remaining.append(alert)
            state.context["price_alerts"] = json.dumps(remaining)
            self.states.save(state)

    @staticmethod
    def _load(state) -> list[dict[str, str]]:
        try:
            value = json.loads(state.context.get("price_alerts", "[]"))
            return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []
        except (json.JSONDecodeError, TypeError):
            return []
