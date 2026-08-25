"""Authorized, admin-only TradingView research commands."""

from datetime import UTC, datetime

from aurex.market.models import Timeframe
from aurex.research.datasets import ResearchDatasetService, ResearchSyncRequest
from aurex.research.tradingview import ProviderError, TradingViewApiConnector


class TradingViewTelegramService:
    """Render safe connection and dataset controls for authorized chats."""

    def __init__(self, connector: TradingViewApiConnector, datasets: ResearchDatasetService) -> None:
        self.connector = connector
        self.datasets = datasets

    async def handle(self, text: str) -> str:
        parts = text.strip().split()
        command = parts[0].lower() if parts else "/tv"
        try:
            if command in {"/tv", "/tv_status", "/tv_test"}:
                return _status_text(await self.connector.test_connection(), self.datasets.repository.list())
            if command == "/tv_symbols":
                query = parts[1] if len(parts) > 1 else "XAUUSD"
                values = await self.connector.search_symbols(query)
                if not values:
                    return "TradingView Research\n\nNo matching symbols were returned."
                lines = [f"{item.get('symbol', '')} — {item.get('instrument_name', item.get('exchange', ''))}" for item in values[:20]]
                return "TradingView Research\n\n" + "\n".join(lines)
            if command == "/tv_dataset":
                values = self.datasets.repository.list()
                if len(parts) >= 3:
                    symbol = parts[1].upper().replace("/", "")
                    timeframe = _timeframe(parts[2])
                    values = tuple(item for item in values if item.symbol == symbol and item.timeframe == timeframe)
                return _dataset_text(values)
            if command == "/tv_sync":
                if len(parts) < 3:
                    return "Usage: /tv_sync XAUUSD 15m [YYYY-MM-DD] [YYYY-MM-DD]"
                symbol = parts[1].upper().replace("/", "")
                timeframe = _timeframe(parts[2])
                start = _parse_utc(parts[3]) if len(parts) > 3 else datetime.now(UTC)
                end = _parse_utc(parts[4]) if len(parts) > 4 else None
                result = await self.datasets.sync(ResearchSyncRequest(symbol=symbol, timeframe=timeframe, start=start, end=end))
                return _dataset_text((result,))
            if command == "/tv_sync_all":
                return "TradingView Research\n\nNo research universe is configured. Use /tv_sync SYMBOL TIMEFRAME."
            if command == "/tv_connect":
                return "TradingView Research\n\nOptional: configure an existing TradingView session token/signature in .env, then use /tv_test."
            return "TradingView Research\n\nCommands: /tv_status, /tv_test, /tv_symbols, /tv_sync, /tv_dataset, /tv_sync_all"
        except (ProviderError, ValueError) as error:
            return f"TradingView Research\n\nRequest rejected: {error}"


def _status_text(status, datasets) -> str:
    state = "CONNECTED ✅" if status.connected else "NOT CONNECTED"
    auth = "VALID" if status.authenticated and status.connected else "NOT CONFIGURED" if not status.authenticated else "UNTESTED"
    capability = status.capabilities
    history = "AVAILABLE" if capability and capability.historical_ohlcv else "UNAVAILABLE"
    realtime = "AVAILABLE" if capability and capability.websocket else "UNAVAILABLE"
    return "TradingView Research\n\n" + f"Status: {state}\nAuthentication: {auth}\nProvider: {status.provider}\nHistorical: {history}\nRealtime: {realtime}\nDatasets: {len(datasets)}\nDetail: {status.detail}"


def _dataset_text(datasets) -> str:
    if not datasets:
        return "TradingView Research\n\nNo datasets found."
    lines = [f"{item.symbol} {item.timeframe.value}: {item.state.value}, {item.candle_count} candles, quality {item.quality_score:.1f}%" for item in datasets]
    return "TradingView Research\n\n" + "\n".join(lines)


def _timeframe(value: str) -> Timeframe:
    normalized = value.strip().upper()
    aliases = {"1M": "M1", "5M": "M5", "15M": "M15", "30M": "M30", "1H": "H1", "4H": "H4", "1D": "D1"}
    return Timeframe(aliases.get(normalized, normalized))


def _parse_utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
