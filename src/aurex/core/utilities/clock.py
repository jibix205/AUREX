"""Time utilities. AUREX persists timestamps in UTC."""

from datetime import UTC, datetime


class UtcClock:
    """Central clock boundary, replaceable in deterministic tests."""

    @staticmethod
    def now() -> datetime:
        """Return a timezone-aware UTC timestamp."""
        return datetime.now(UTC)
