"""Runtime lifecycle controller with graceful broker and scheduler shutdown."""
import asyncio
from dataclasses import dataclass

from aurex.runtime.bootstrap import RuntimeContainer
from aurex.runtime.pipeline_handler import RuntimeTradingPipelineHandler
from aurex.runtime.scheduler import AsyncRuntimeScheduler
from aurex.scheduler import SchedulerJob, SchedulerPriority


@dataclass
class RuntimeLifecycle:
    """Owns startup/shutdown sequencing without accessing MT5 directly."""

    container: RuntimeContainer
    scheduler_loop: AsyncRuntimeScheduler
    managed_services: tuple[object, ...] = ()
    _task: asyncio.Task[None] | None = None

    async def startup(self, start_scheduler: bool = True) -> None:
        """Connect/discover first; callers may validate readiness before scheduler startup."""
        await self.container.broker.connect()
        await self.container.broker.inspect_capabilities()
        if start_scheduler:
            self._task = asyncio.create_task(self.scheduler_loop.run_forever())

    async def register_profile_services(self, registrar, profile, services, handlers):
        """Apply public profile/readiness gates before service registration."""
        return await registrar.register(profile, services, handlers)

    async def start_scheduler(self, trading_interval_seconds: float = 1.0) -> None:
        """Start the already-composed scheduler after readiness validation."""
        if self._task is None:
            if self.container.trading_pipeline is not None:
                await self.container.scheduler.register(SchedulerJob(job_id="trading_pipeline", job_name="Trading Pipeline", category="strategy_cycle", priority=SchedulerPriority.NORMAL, interval=__import__("datetime").timedelta(seconds=trading_interval_seconds)), RuntimeTradingPipelineHandler(self.container.trading_pipeline))
            self._task = asyncio.create_task(self.scheduler_loop.run_forever())

    async def shutdown(self) -> None:
        """Stop jobs, wait for loop completion, then disconnect through BrokerAdapter."""
        self.scheduler_loop.stop()
        if self._task:
            await self._task
        for service in reversed(self.managed_services):
            close = getattr(service, "close", None) or getattr(service, "shutdown", None) or getattr(service, "stop", None)
            if close:
                result = close()
                if asyncio.iscoroutine(result):
                    await result
        await self.container.broker.disconnect()

    async def restart(self) -> None:
        """Perform a controlled public-interface shutdown/startup sequence."""
        await self.shutdown()
        await self.startup()

    async def health_check(self) -> bool:
        """Return normalized broker-adapter connection state."""
        return self.container.broker.is_connected
