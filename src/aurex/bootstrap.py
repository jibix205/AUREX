"""Application composition root.

Only this layer will assemble concrete adapters in later modules. Domain services
must depend on contracts, never directly on MT5, Telegram, or SQLite.
"""

from pathlib import Path

from aurex.core.config import ConfigurationManager
from aurex.core.logging import configure_logging
from aurex.core.models.runtime import RuntimeContext
from aurex.core.utilities.clock import UtcClock
from aurex.core.utilities.identifiers import new_correlation_id


class ApplicationBootstrap:
    """Creates the minimum runtime context without starting trading services."""

    def run(self) -> RuntimeContext:
        """Build and report a safe foundation-only application context."""
        logger = configure_logging(log_directory=self._project_root() / "logs" / "application")
        configuration = ConfigurationManager(self._project_root() / "config").load_base()
        context = RuntimeContext(
            correlation_id=new_correlation_id(),
            started_at=UtcClock.now(),
            environment=configuration.environment,
            profile=configuration.active_profile,
        )
        logger.info(
            "AUREX foundation bootstrap completed; no trading services were started.",
            extra={"correlation_id": context.correlation_id},
        )
        return context

    @staticmethod
    def _project_root() -> Path:
        """Locate the repository root when launched through the installed package."""
        return Path(__file__).resolve().parents[2]
