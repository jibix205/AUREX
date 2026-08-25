"""Read-only MT5 and runtime latency profiling."""
from __future__ import annotations

import inspect
from dataclasses import dataclass
from datetime import UTC, datetime
from time import perf_counter
from typing import Any, Awaitable, Callable

from aurex.observability.metrics import MetricsRegistry


@dataclass(frozen=True)
class LatencySummary:
    samples: int
    minimum_ms: float
    median_ms: float
    p95_ms: float
    p99_ms: float
    maximum_ms: float

    def as_dict(self) -> dict[str, float | int]:
        return {"samples": self.samples, "min_ms": self.minimum_ms, "median_ms": self.median_ms,
                "p95_ms": self.p95_ms, "p99_ms": self.p99_ms, "max_ms": self.maximum_ms}


@dataclass(frozen=True)
class LatencyProfile:
    measured_at: datetime
    samples: dict[str, LatencySummary]
    quote_age_ms: dict[str, float]
    errors: dict[str, str]

    def as_dict(self) -> dict[str, Any]:
        return {"measured_at": self.measured_at.isoformat(),
                "samples": {name: value.as_dict() for name, value in self.samples.items()},
                "quote_age_ms": dict(self.quote_age_ms), "errors": dict(self.errors)}


def summarize(values: list[float]) -> LatencySummary:
    if not values:
        raise ValueError("At least one latency sample is required.")
    ordered = sorted(float(value) for value in values)

    def percentile(percent: float) -> float:
        index = (len(ordered) - 1) * percent
        lower = int(index)
        upper = min(lower + 1, len(ordered) - 1)
        return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)

    return LatencySummary(len(ordered), ordered[0], percentile(.50), percentile(.95),
                          percentile(.99), ordered[-1])


class ReadOnlyLatencyProfiler:
    """Measure supplied read-only operations and persist a server health profile."""

    def __init__(self, metrics: MetricsRegistry | None = None, knowledge: Any | None = None) -> None:
        self.metrics, self.knowledge = metrics, knowledge

    async def measure(self, operations: dict[str, Callable[[], Any | Awaitable[Any]]], *,
                      samples: int = 5, account_id: str | None = None) -> LatencyProfile:
        if samples < 1:
            raise ValueError("samples must be positive")
        timings: dict[str, list[float]] = {}
        quote_age: dict[str, float] = {}
        errors: dict[str, str] = {}
        for name, operation in operations.items():
            values: list[float] = []
            for _ in range(samples):
                started = perf_counter()
                try:
                    result = operation()
                    if inspect.isawaitable(result):
                        result = await result
                    values.append((perf_counter() - started) * 1000)
                    if isinstance(result, dict):
                        raw = result.get("time_msc", result.get("time"))
                        if raw is not None:
                            timestamp = float(raw) / (1000 if float(raw) > 10_000_000_000 else 1)
                            quote_age[name] = max(0.0, datetime.now(UTC).timestamp() - timestamp) * 1000
                except Exception as error:
                    errors[name] = str(error)
            if values:
                timings[name] = values
                summary = summarize(values)
                if self.metrics:
                    self.metrics.gauge(f"latency.{name}.median_ms", summary.median_ms)
                    self.metrics.gauge(f"latency.{name}.p95_ms", summary.p95_ms)
                    self.metrics.gauge(f"latency.{name}.p99_ms", summary.p99_ms)
        profile = LatencyProfile(datetime.now(UTC), {n: summarize(v) for n, v in timings.items()}, quote_age, errors)
        if self.knowledge is not None:
            self.knowledge.upsert_knowledge("execution_health_profile", "latest", profile.as_dict(), profile.measured_at, account_id)
        return profile
