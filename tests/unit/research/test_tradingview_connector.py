from datetime import UTC, datetime

import pytest

from aurex.infrastructure.database import SQLiteDatabase
from aurex.market.models import Timeframe
from aurex.research.csv import TradingViewCsvImporter
from aurex.research.datasets import DatasetState, ResearchDataset, ResearchDatasetRepository, ResearchDatasetService, ResearchSyncRequest
from aurex.research.tradingview import ProviderError, TradingViewApiConnector
from aurex.runtime.env import EnvSecretProvider


class FakeRunner:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    async def run(self, request):
        self.calls.append(dict(request))
        return self.payload(request) if callable(self.payload) else self.payload


def candle_payload(*, timestamp=1787652000, close="1.5"):
    return {"ok": True, "candles": [{"time": timestamp, "open": "1", "high": "2", "low": ".5", "close": close, "volume": "4"}]}


@pytest.mark.asyncio
async def test_connector_parses_repository_candles_and_never_reports_session_values():
    runner = FakeRunner(candle_payload())
    connector = TradingViewApiConnector(
        EnvSecretProvider({"AUREX_TRADINGVIEW_SESSION_TOKEN": "secret-value"}), runner=runner
    )
    candles = await connector.fetch_candles("XAUUSD", Timeframe.M15, datetime(2026, 8, 25, tzinfo=UTC), datetime(2026, 8, 26, tzinfo=UTC))
    assert len(candles) == 1
    assert candles[0].symbol == "XAUUSD"
    assert "secret-value" not in str(connector.status())
    assert runner.calls[0]["symbol"] == "XAUUSD"
    assert runner.calls[0]["timeframe"] == "15"


@pytest.mark.asyncio
async def test_connector_maps_qualified_symbols_and_time_range():
    runner = FakeRunner(candle_payload())
    connector = TradingViewApiConnector(
        EnvSecretProvider({"AUREX_TRADINGVIEW_SYMBOL_MAP": "XAUUSD=FOREXCOM:XAUUSD"}), runner=runner
    )
    await connector.fetch_candles("XAUUSD", Timeframe.H1, datetime(2026, 8, 25, tzinfo=UTC))
    assert runner.calls[0]["symbol"] == "FOREXCOM:XAUUSD"
    assert runner.calls[0]["timeframe"] == "60"
    assert runner.calls[0]["end"] >= runner.calls[0]["start"]


@pytest.mark.asyncio
async def test_connector_searches_symbols_via_repository():
    runner = FakeRunner({"ok": True, "symbols": [{"id": "FOREXCOM:XAUUSD", "symbol": "XAUUSD"}]})
    connector = TradingViewApiConnector(EnvSecretProvider({}), runner=runner)
    values = await connector.search_symbols("XAUUSD")
    assert values[0]["id"] == "FOREXCOM:XAUUSD"
    assert runner.calls == [{"operation": "search", "query": "XAUUSD"}]


@pytest.mark.asyncio
async def test_dataset_sync_persists_source_isolated_metadata(tmp_path):
    database = SQLiteDatabase(tmp_path / "research.db")
    connector = TradingViewApiConnector(EnvSecretProvider({}), runner=FakeRunner(candle_payload()))
    service = ResearchDatasetService(ResearchDatasetRepository(database), connector)
    result = await service.sync(ResearchSyncRequest(symbol="XAUUSD", timeframe=Timeframe.M15, start=datetime(2026, 8, 25, tzinfo=UTC), end=datetime(2026, 8, 26, tzinfo=UTC)))
    assert result.state is DatasetState.READY
    assert result.source == "TRADINGVIEW_API"
    assert result.provider == connector.provider
    assert result.candle_count == 1
    assert service.repository.latest(connector.source, connector.provider, "XAUUSD", Timeframe.M15) == result
    stored = service.repository.candles(result.dataset_id)
    assert stored[0].symbol == "XAUUSD"
    assert stored[0].timeframe is Timeframe.M15


def test_dataset_correction_is_recorded_and_original_is_not_overwritten(tmp_path):
    from aurex.market.models import Candle

    database = SQLiteDatabase(tmp_path / "correction.db")
    repository = ResearchDatasetRepository(database)
    now = datetime(2026, 8, 25, tzinfo=UTC)
    dataset = ResearchDataset(
        dataset_id="dataset", source="TRADINGVIEW_API", provider="TradingView-API (jibix205/TradingView-API)", symbol="XAUUSD",
        timeframe=Timeframe.M15, dataset_version=1, state=DatasetState.READY,
        created_at=now, updated_at=now,
    )
    repository.save(dataset)
    original = Candle(symbol="XAUUSD", timeframe=Timeframe.M15, open_time=now, open=1, high=2, low=.5, close=1.5, volume=1)
    corrected = original.model_copy(update={"close": 1.7})
    repository.append("dataset", (original,))
    with pytest.raises(ProviderError, match="Historical correction"):
        repository.append("dataset", (corrected,))
    assert repository.candles("dataset")[0].close == 1.5


def test_csv_importer_is_retained_as_fallback(tmp_path):
    path = tmp_path / "tv.csv"
    path.write_text("time,open,high,low,close,volume\n2026-08-25T10:00:00Z,1,2,.5,1.5,4\n", encoding="utf-8")
    candles = TradingViewCsvImporter().import_file(path, symbol="XAUUSD", timeframe=Timeframe.M15)
    assert candles[0].open_time.tzinfo is UTC
    assert candles[0].close == 1.5
