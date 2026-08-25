"""TradingView CSV fallback importer for research-only datasets."""

from __future__ import annotations

import csv
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from aurex.market.models import Candle, Timeframe
from aurex.research.tradingview import ProviderError


class TradingViewCsvImporter:
    """Import exported TradingView OHLCV files without mixing source metadata."""

    source = "TRADINGVIEW_CSV"
    provider = "TradingView CSV"

    def import_file(
        self,
        path: Path,
        *,
        symbol: str,
        timeframe: Timeframe,
    ) -> tuple[Candle, ...]:
        if not path.is_file():
            raise ProviderError(f"CSV file not found: {path.name}.")
        try:
            with path.open("r", encoding="utf-8-sig", newline="") as handle:
                rows = csv.DictReader(handle)
                if rows.fieldnames is None:
                    raise ProviderError("CSV has no header.")
                fields = {item.strip().lower() for item in rows.fieldnames}
                required = {"open", "high", "low", "close"}
                if not required.issubset(fields):
                    raise ProviderError("CSV must contain open, high, low, and close columns.")
                result = [_row_to_candle(row, symbol, timeframe) for row in rows]
        except (OSError, csv.Error) as error:
            raise ProviderError("Unable to read TradingView CSV.") from error
        return tuple(sorted({item.open_time: item for item in result}.values(), key=lambda item: item.open_time))


def _row_to_candle(row: dict[str, str], symbol: str, timeframe: Timeframe) -> Candle:
    normalized = {str(key).strip().lower(): value for key, value in row.items()}
    raw_time = normalized.get("time") or normalized.get("datetime") or normalized.get("date")
    if not raw_time:
        raise ProviderError("CSV row has no time/datetime/date column.")
    try:
        timestamp = datetime.fromisoformat(raw_time.strip().replace("Z", "+00:00"))
        timestamp = timestamp.replace(tzinfo=UTC) if timestamp.tzinfo is None else timestamp.astimezone(UTC)
        return Candle(
            symbol=symbol,
            timeframe=timeframe,
            open_time=timestamp,
            open=Decimal(str(normalized["open"])),
            high=Decimal(str(normalized["high"])),
            low=Decimal(str(normalized["low"])),
            close=Decimal(str(normalized["close"])),
            volume=Decimal(str(normalized.get("volume", "0") or "0")),
        )
    except (KeyError, InvalidOperation, ValueError, TypeError) as error:
        raise ProviderError("CSV contains an invalid OHLCV row.") from error
