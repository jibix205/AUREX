"""Small dependency-free structured metric registry."""

from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from time import perf_counter


class MetricsRegistry:
    """Collect counters, gauges, and timing summaries for later exporters."""

    def __init__(self) -> None:
        self._counters: dict[str, float] = defaultdict(float)
        self._gauges: dict[str, float] = {}
        self._timings: dict[str, list[float]] = defaultdict(list)

    def increment(self, name: str, value: float = 1) -> None:
        """Increase a counter."""
        self._counters[name] += value

    def gauge(self, name: str, value: float) -> None:
        """Set an instantaneous measurement."""
        self._gauges[name] = value

    @contextmanager
    def measure(self, name: str) -> Iterator[None]:
        """Measure a synchronous operation in milliseconds."""
        started = perf_counter()
        try:
            yield
        finally:
            self._timings[name].append((perf_counter() - started) * 1000)

    def snapshot(self) -> dict[str, float]:
        """Return a serializable metric snapshot including average timings."""
        result = {**self._counters, **self._gauges}
        result.update({f"{name}.avg_ms": sum(values) / len(values) for name, values in self._timings.items() if values})
        return result
