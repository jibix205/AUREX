import asyncio
from pathlib import Path

from aurex.infrastructure.broker import MT5BrokerAdapter
from aurex.infrastructure.database import KnowledgeBaseRepository, SQLiteDatabase
from aurex.intelligence import EventBus
from aurex.observability import MetricsRegistry


class FakeMT5Gateway:
    def initialize(self) -> bool:
        return True

    def shutdown(self) -> None:
        return None

    def last_error(self) -> str:
        return "none"

    def terminal_info(self) -> dict[str, object]:
        return {"name": "MetaTrader 5", "build": 4200, "company": "Fake Markets"}

    def account_info(self) -> dict[str, object]:
        return {"login": 12345, "company": "Fake Markets", "server": "Fake-Demo", "name": "Demo",
                "currency": "USD", "leverage": 100, "margin_mode": "hedging", "balance": 10000,
                "equity": 10050, "margin_free": 9000, "margin_level": 1100, "credit": 0,
                "trade_allowed": True, "trade_expert": True}

    def symbols(self) -> list[dict[str, object]]:
        return [
            {"name": "GOLD.pro", "path": "Metals\\Gold", "trade_contract_size": 100, "trade_tick_size": 0.01,
             "trade_tick_value": 1, "digits": 2, "point": 0.01, "volume_min": 0.01, "volume_max": 100,
             "volume_step": 0.01, "trade_stops_level": 10, "trade_freeze_level": 5, "trade_mode": 4,
             "trade_exemode": "market", "visible": True},
            {"name": "BTCUSD.cash", "path": "Crypto\\BTC", "trade_contract_size": 1, "trade_tick_size": 0.01,
             "trade_tick_value": 0.01, "digits": 2, "point": 0.01, "volume_min": 0.01, "volume_max": 10,
             "volume_step": 0.01, "trade_mode": 4, "visible": True},
        ]

    def symbol_sessions(self, symbol: str) -> list[dict[str, object]]:
        return [] if symbol == "BTCUSD.cash" else [{"day_of_week": 1, "start": "00:00", "end": "23:59"}]


def test_discovers_persists_and_publishes_broker_capability_report(tmp_path: Path) -> None:
    async def scenario() -> None:
        database = SQLiteDatabase(tmp_path / "aurex.db")
        database.migrate()
        repository = KnowledgeBaseRepository(database)
        received: list[str] = []

        async def capture(event: object) -> None:
            received.append(getattr(event, "event_type"))

        bus = EventBus()
        bus.subscribe("broker.connected", capture)
        adapter = MT5BrokerAdapter(FakeMT5Gateway(), bus, repository, MetricsRegistry())
        await adapter.connect()
        report = await adapter.inspect_capabilities()
        assert report.broker_name == "Fake Markets"
        assert report.account.account_number == "12345"
        assert report.symbols[0].canonical_symbol == "XAUUSDC"
        assert report.symbols[1].canonical_symbol == "BTCUSDC"
        assert report.symbols[1].continuous_market is True
        assert received == ["broker.connected"]
        stored = repository.get_knowledge("broker_capability_report", "12345", "12345")
        assert stored is not None
        assert stored["broker_server"] == "Fake-Demo"
        assert len(stored["symbols"]) == 2

    asyncio.run(scenario())
