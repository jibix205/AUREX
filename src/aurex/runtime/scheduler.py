"""Async runtime loop over the public RuntimeScheduler interface."""
import asyncio
import logging
from datetime import UTC, datetime

from aurex.scheduler import RuntimeScheduler


class AsyncRuntimeScheduler:
    """Runs due public scheduler jobs at a fixed polling cadence."""

    def __init__(self, scheduler: RuntimeScheduler, interval_seconds: float = 1.0) -> None:
        self._scheduler = scheduler
        self._interval = interval_seconds
        self._stop = asyncio.Event()
        self._logger = logging.getLogger("aurex.runtime.scheduler")

    async def run_forever(self) -> None:
        """Run scheduler cycles until stop() is requested."""
        await self._scheduler.start()
        try:
            while not self._stop.is_set():
                try:
                    await self._scheduler.run_due(datetime.now(UTC))
                except Exception:
                    self._logger.exception("Runtime scheduler cycle failed.")
                try:
                    await asyncio.wait_for(self._stop.wait(), timeout=self._interval)
                except TimeoutError:
                    pass
        finally:
            await self._scheduler.stop()

    def stop(self) -> None:
        """Request graceful termination after the active cycle."""
        self._stop.set()
