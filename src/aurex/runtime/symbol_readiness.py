"""Read-only logical-to-broker symbol resolution and quote readiness."""

from datetime import UTC, datetime
from typing import Any

from aurex.runtime.readiness import SymbolReadiness


async def probe_configured_symbols(broker: Any, profile: Any) -> tuple[SymbolReadiness, ...]:
    """Probe exactly the configured broker mappings; never substitute an asset."""
    report = await broker.inspect_capabilities()
    by_canonical = {item.canonical_symbol: item for item in report.symbols}
    by_broker = {item.broker_symbol: item for item in report.symbols}
    results: list[SymbolReadiness] = []
    for logical in profile.enabled_symbols:
        settings = profile.symbol_configuration.get(logical, {})
        configured = str(settings.get("broker_symbol") or "").strip() or None
        spec = by_broker.get(configured) if configured else by_canonical.get(logical)
        broker_symbol = configured or (spec.broker_symbol if spec else None)
        if spec is None or broker_symbol is None:
            results.append(SymbolReadiness(logical, broker_symbol, False, "Configured broker symbol is missing"))
            continue
        try:
            probe = await broker.probe_symbol(broker_symbol)
            tick = probe.get("tick") or {}
            bid = float(tick.get("bid") or 0)
            ask = float(tick.get("ask") or 0)
            raw_time = tick.get("time")
            age = None
            if raw_time:
                age = max(0.0, (datetime.now(UTC).timestamp() - float(raw_time)) * 1000)
            ready = bool(spec.trading_allowed and probe.get("selected") and bid > 0 and ask > 0 and ask >= bid)
            detail = "Selected, tradable, and quoted" if ready else "Symbol unavailable, not tradable, or quote invalid"
            results.append(SymbolReadiness(logical, broker_symbol, ready, detail, bid, ask, ask - bid, age))
        except Exception as error:  # fail closed per symbol, keep other symbols observable
            results.append(SymbolReadiness(logical, broker_symbol, False, f"Symbol probe failed: {error}"))
    return tuple(results)


def ready_mapping(status: tuple[SymbolReadiness, ...]) -> dict[str, str]:
    return {item.logical_symbol: item.broker_symbol for item in status if item.ready and item.broker_symbol}
