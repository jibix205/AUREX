import asyncio

from aurex.aic.capture import ChartCaptureEngine
from aurex.aic.models import ChartPhase
from aurex.aic.storage import AICStorage
from aurex.aic.vision import VisionEngine
from aurex.market.models import Timeframe


def test_storage_capture_and_vision_cover_required_observations(tmp_path, knowledge, candles):
    async def run():
        storage = AICStorage(tmp_path / "aic")
        storage.initialize()

        async def provider(symbol, timeframe, count):
            return tuple(item.model_copy(update={"timeframe": timeframe}) for item in candles[-count:])

        capture = ChartCaptureEngine(storage, provider, knowledge)
        artifact = await capture.capture(
            trade_id="trade-1",
            account_id="account",
            broker="Broker",
            strategy="Strategy",
            symbol="XAUUSDC",
            timeframe=Timeframe.M5,
            phase=ChartPhase.BEFORE,
        )
        assert artifact.path.is_file()
        assert "before" in artifact.path.parts
        analysis = VisionEngine(storage, knowledge).analyze(artifact)
        assert analysis.annotated_path and analysis.annotated_path.is_file()
        assert {item.name for item in analysis.detections} == set(VisionEngine.DETECTION_NAMES)
        assert analysis.candle_count > 100

    asyncio.run(run())


def test_storage_initializes_required_areas(tmp_path):
    storage = AICStorage(tmp_path / "aic")
    storage.initialize()
    for area in (*storage.AREAS,):
        assert (storage.root / area).is_dir()
    for phase in ("before", "during", "after"):
        assert (storage.root / "charts" / phase).is_dir()
    assert {item.value for item in ChartCaptureEngine.SUPPORTED_TIMEFRAMES} == {
        "M1", "M5", "M15", "M30", "H1", "H4", "D1"
    }
