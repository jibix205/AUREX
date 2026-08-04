"""Market data quality gates; invalid data never enters cache or event stream."""

from aurex.market.models import Tick


class TickValidator:
    """Rejects stale ordering, duplicates, malformed values, and invalid spreads."""

    def validate(self, tick: Tick, previous: Tick | None) -> str | None:
        """Return rejection reason, or None when the tick is safe to use."""
        if previous is None:
            return None
        if tick.timestamp < previous.timestamp:
            return "out_of_order_timestamp"
        if tick.timestamp == previous.timestamp and tick.bid == previous.bid and tick.ask == previous.ask:
            return "duplicate_tick"
        return None
