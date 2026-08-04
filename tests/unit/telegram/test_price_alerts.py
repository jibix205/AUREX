import asyncio
from decimal import Decimal
from types import SimpleNamespace

from aurex.telegram.price_alerts import TelegramPriceAlertService
from aurex.telegram.state import TelegramStateRepository


class Analyzer:
    price = Decimal("100")

    async def quote(self, symbol):
        capability = SimpleNamespace(canonical_symbol="BTCUSDC", broker_symbol="BTCUSDm")
        tick = SimpleNamespace(bid=self.price, ask=self.price)
        return capability, tick


class Transport:
    def __init__(self):
        self.messages = []

    async def send_message(self, chat_id, text, parse_mode=None):
        self.messages.append((chat_id, text, parse_mode))


def test_price_alert_persists_and_triggers_once(tmp_path):
    async def run():
        analyzer = Analyzer()
        transport = Transport()
        states = TelegramStateRepository(tmp_path / "states.json")
        service = TelegramPriceAlertService(analyzer, states, transport)
        message = await service.create("1", "BTC", "110")
        assert "at or above 110" in message
        await service.check()
        assert transport.messages == []
        analyzer.price = Decimal("111")
        await service.check()
        await service.check()
        assert len(transport.messages) == 1
        assert "Current MT5 price:</b> 111" in transport.messages[0][1]

    asyncio.run(run())
