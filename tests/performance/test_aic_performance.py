import asyncio
from time import perf_counter

from aurex.aic.capture import ChartCaptureEngine
from aurex.aic.models import ChartPhase
from aurex.aic.storage import AICStorage
from aurex.aic.vision import VisionEngine
from aurex.market.models import Timeframe


def test_capture_and_vision_complete_within_interactive_budget(tmp_path, candles):
    async def run():
        storage = AICStorage(tmp_path / "aic")
        storage.initialize()

        async def provider(symbol, timeframe, count):
            return candles[-count:]

        started = perf_counter()
        artifact = await ChartCaptureEngine(storage, provider).capture(
            trade_id="performance",
            account_id="account",
            broker="Broker",
            strategy="Strategy",
            symbol="XAUUSDC",
            timeframe=Timeframe.M5,
            phase=ChartPhase.MANUAL,
        )
        VisionEngine(storage).analyze(artifact)
        assert perf_counter() - started < 5

    asyncio.run(run())
