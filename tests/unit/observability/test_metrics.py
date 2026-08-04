from aurex.observability import MetricsRegistry


def test_metrics_collect_counters_gauges_and_timings() -> None:
    metrics = MetricsRegistry()
    metrics.increment("orders.executed")
    metrics.gauge("event_queue.size", 3)
    with metrics.measure("risk.approval"):
        pass
    snapshot = metrics.snapshot()
    assert snapshot["orders.executed"] == 1
    assert snapshot["event_queue.size"] == 3
    assert snapshot["risk.approval.avg_ms"] >= 0
