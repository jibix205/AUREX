"""Persistent research datasets and synchronization orchestration."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from aurex.infrastructure.database import SQLiteDatabase
from aurex.market.models import Candle, Timeframe
from aurex.research.csv import TradingViewCsvImporter
from aurex.research.tradingview import ProviderError, TradingViewApiConnector


class DatasetState(StrEnum):
    DISCOVERING = "DISCOVERING"
    DOWNLOADING = "DOWNLOADING"
    VALIDATING = "VALIDATING"
    NORMALIZING = "NORMALIZING"
    READY = "READY"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"
    STALE = "STALE"


class DataQuality(BaseModel):
    model_config = ConfigDict(frozen=True)

    candle_count: int = Field(default=0, ge=0)
    duplicate_count: int = Field(default=0, ge=0)
    gap_count: int = Field(default=0, ge=0)
    invalid_count: int = Field(default=0, ge=0)
    quality_score: float = Field(default=0, ge=0, le=100)


class ResearchDataset(BaseModel):
    model_config = ConfigDict(frozen=True)

    dataset_id: str
    source: str
    provider: str
    symbol: str
    timeframe: Timeframe
    dataset_version: int = Field(ge=1)
    state: DatasetState
    start_timestamp: datetime | None = None
    end_timestamp: datetime | None = None
    candle_count: int = Field(default=0, ge=0)
    quality_score: float = Field(default=0, ge=0, le=100)
    duplicate_count: int = Field(default=0, ge=0)
    gap_count: int = Field(default=0, ge=0)
    last_downloaded_timestamp: datetime | None = None
    last_verified_timestamp: datetime | None = None
    created_at: datetime
    updated_at: datetime
    error: str | None = None


class ResearchSyncRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    symbol: str
    timeframe: Timeframe
    start: datetime
    end: datetime | None = None


class ResearchDatasetRepository:
    """SQLite persistence for source-isolated datasets and canonical candles."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self._database = database
        self._database.migrate()

    def save(self, dataset: ResearchDataset) -> None:
        with self._database.connection() as connection:
            connection.execute(
                """INSERT INTO research_datasets
                (dataset_id,source,provider,symbol,timeframe,dataset_version,state,start_timestamp,end_timestamp,
                 candle_count,quality_score,duplicate_count,gap_count,last_downloaded_timestamp,last_verified_timestamp,
                 created_at,updated_at,error)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(dataset_id) DO UPDATE SET state=excluded.state,start_timestamp=excluded.start_timestamp,
                 end_timestamp=excluded.end_timestamp,candle_count=excluded.candle_count,quality_score=excluded.quality_score,
                 duplicate_count=excluded.duplicate_count,gap_count=excluded.gap_count,
                 last_downloaded_timestamp=excluded.last_downloaded_timestamp,
                 last_verified_timestamp=excluded.last_verified_timestamp,updated_at=excluded.updated_at,error=excluded.error""",
                (
                    dataset.dataset_id,
                    dataset.source,
                    dataset.provider,
                    dataset.symbol,
                    dataset.timeframe.value,
                    dataset.dataset_version,
                    dataset.state.value,
                    _iso(dataset.start_timestamp),
                    _iso(dataset.end_timestamp),
                    dataset.candle_count,
                    dataset.quality_score,
                    dataset.duplicate_count,
                    dataset.gap_count,
                    _iso(dataset.last_downloaded_timestamp),
                    _iso(dataset.last_verified_timestamp),
                    _iso(dataset.created_at),
                    _iso(dataset.updated_at),
                    dataset.error,
                ),
            )

    def latest(self, source: str, provider: str, symbol: str, timeframe: Timeframe) -> ResearchDataset | None:
        with self._database.connection() as connection:
            row = connection.execute(
                """SELECT * FROM research_datasets WHERE source=? AND provider=? AND symbol=? AND timeframe=?
                ORDER BY dataset_version DESC LIMIT 1""",
                (source, provider, symbol, timeframe.value),
            ).fetchone()
        return _dataset_from_row(row) if row else None

    def list(self) -> tuple[ResearchDataset, ...]:
        with self._database.connection() as connection:
            rows = connection.execute("SELECT * FROM research_datasets ORDER BY updated_at DESC").fetchall()
        return tuple(_dataset_from_row(row) for row in rows)

    def append(self, dataset_id: str, candles: tuple[Candle, ...]) -> int:
        corrections: list[tuple[str, str, str]] = []
        with self._database.connection() as connection:
            dataset_row = connection.execute(
                "SELECT symbol, timeframe FROM research_datasets WHERE dataset_id=?", (dataset_id,)
            ).fetchone()
            if dataset_row is None:
                raise ProviderError("Research dataset does not exist.")
            expected_symbol = str(dataset_row["symbol"]).upper().replace("/", "")
            expected_timeframe = Timeframe(dataset_row["timeframe"])
            for candle in candles:
                candle_symbol = candle.symbol.upper().replace("/", "")
                if candle_symbol != expected_symbol or candle.timeframe != expected_timeframe:
                    raise ProviderError("Candle identity does not match the research dataset.")
            before = connection.total_changes
            for candle in candles:
                existing = connection.execute(
                    "SELECT open,high,low,close,volume FROM research_candles WHERE dataset_id=? AND open_time=?",
                    (dataset_id, _iso(candle.open_time)),
                ).fetchone()
                if existing and tuple(str(existing[item]) for item in ("open", "high", "low", "close", "volume")) != tuple(
                    str(getattr(candle, item)) for item in ("open", "high", "low", "close", "volume")
                ):
                    corrections.append(
                        (
                            _iso(candle.open_time) or "",
                            json.dumps({item: str(existing[item]) for item in ("open", "high", "low", "close", "volume")}, sort_keys=True),
                            json.dumps({item: str(getattr(candle, item)) for item in ("open", "high", "low", "close", "volume")}, sort_keys=True),
                        )
                    )
            if corrections:
                # Leave the original candle untouched; the correction is
                # persisted below in a separate transaction and surfaced to
                # the caller so a new dataset version can be reviewed.
                pass
            else:
                connection.executemany(
                    """INSERT OR IGNORE INTO research_candles
                    (dataset_id,open_time,open,high,low,close,volume) VALUES (?,?,?,?,?,?,?)""",
                    [
                        (dataset_id, _iso(candle.open_time), str(candle.open), str(candle.high), str(candle.low), str(candle.close), str(candle.volume))
                        for candle in candles
                    ],
                )
                return connection.total_changes - before
        if corrections:
            self.record_corrections(dataset_id, tuple(corrections))
            raise ProviderError("Historical correction detected; review the correction record before creating a new dataset version.")

    def record_corrections(self, dataset_id: str, corrections: tuple[tuple[str, str, str], ...]) -> None:
        with self._database.connection() as connection:
            connection.executemany(
                "INSERT INTO research_corrections(dataset_id,open_time,existing_ohlcv,incoming_ohlcv,detected_at) VALUES (?,?,?,?,?)",
                [(dataset_id, open_time, existing, incoming, datetime.now(UTC).isoformat()) for open_time, existing, incoming in corrections],
            )

    def candles(self, dataset_id: str) -> tuple[Candle, ...]:
        with self._database.connection() as connection:
            rows = connection.execute(
                """SELECT c.*, d.symbol AS dataset_symbol, d.timeframe AS dataset_timeframe
                   FROM research_candles AS c
                   JOIN research_datasets AS d ON d.dataset_id = c.dataset_id
                   WHERE c.dataset_id=? ORDER BY c.open_time""",
                (dataset_id,),
            ).fetchall()
        return tuple(
            Candle(
                # Candle rows intentionally store only canonical OHLCV.  The
                # dataset metadata is the source of truth for identity; do
                # not silently return an empty symbol/M1 timeframe here.
                symbol=row["dataset_symbol"],
                timeframe=Timeframe(row["dataset_timeframe"]),
                open_time=_parse_time(row["open_time"]),
                open=row["open"],
                high=row["high"],
                low=row["low"],
                close=row["close"],
                volume=row["volume"],
            )
            for row in rows
        )


class ResearchDatasetService:
    """Synchronize provider or CSV data into source-isolated datasets."""

    def __init__(self, repository: ResearchDatasetRepository, connector: TradingViewApiConnector) -> None:
        self.repository = repository
        self.connector = connector
        self._locks: set[tuple[str, str, str, str]] = set()

    async def sync(self, request: ResearchSyncRequest) -> ResearchDataset:
        symbol = request.symbol.upper().replace("/", "")
        key = (self.connector.source, self.connector.provider, symbol, request.timeframe.value)
        if key in self._locks:
            raise ProviderError("A synchronization for this symbol and timeframe is already running.")
        self._locks.add(key)
        try:
            now = datetime.now(UTC)
            existing = self.repository.latest(self.connector.source, self.connector.provider, symbol, request.timeframe)
            dataset = existing or ResearchDataset(
                dataset_id=str(uuid.uuid4()),
                source=self.connector.source,
                provider=self.connector.provider,
                symbol=symbol,
                timeframe=request.timeframe,
                dataset_version=1,
                state=DatasetState.DISCOVERING,
                created_at=now,
                updated_at=now,
            )
            start = _utc(request.start)
            if existing and existing.last_downloaded_timestamp:
                start = max(start, existing.last_downloaded_timestamp + timedelta(seconds=request.timeframe.seconds))
            self.repository.save(dataset.model_copy(update={"state": DatasetState.DOWNLOADING, "updated_at": now, "error": None}))
            candles = await self.connector.fetch_candles(symbol, request.timeframe, start, request.end)
            self.repository.save(dataset.model_copy(update={"state": DatasetState.VALIDATING, "updated_at": datetime.now(UTC)}))
            inserted = self.repository.append(dataset.dataset_id, candles)
            all_candles = _with_identity(self.repository.candles(dataset.dataset_id), symbol, request.timeframe)
            # ``append`` is idempotent.  Only rows rejected by the primary
            # key are duplicates; counting every fetched candle as a duplicate
            # would incorrectly lower quality to 98% (or worse) on a clean
            # dataset.
            quality = _quality(all_candles, request.timeframe, max(0, len(candles) - inserted))
            updated = datetime.now(UTC)
            result = dataset.model_copy(
                update={
                    "state": DatasetState.READY if quality.invalid_count == 0 else DatasetState.PARTIAL,
                    "start_timestamp": all_candles[0].open_time if all_candles else dataset.start_timestamp,
                    "end_timestamp": all_candles[-1].open_time if all_candles else dataset.end_timestamp,
                    "candle_count": quality.candle_count,
                    "quality_score": quality.quality_score,
                    "duplicate_count": quality.duplicate_count,
                    "gap_count": quality.gap_count,
                    "last_downloaded_timestamp": all_candles[-1].open_time if all_candles else dataset.last_downloaded_timestamp,
                    "last_verified_timestamp": updated,
                    "updated_at": updated,
                    "error": None,
                }
            )
            self.repository.save(result)
            return result
        except Exception as error:
            if "dataset" in locals():
                # A provider correction is deliberately not ingested.  Keep
                # the last known-good candles usable while surfacing the
                # dataset as stale for explicit review/versioning instead of
                # falsely declaring the historical dataset failed.
                state = (
                    DatasetState.STALE
                    if isinstance(error, ProviderError) and "Historical correction detected" in str(error)
                    else DatasetState.FAILED
                )
                self.repository.save(dataset.model_copy(update={"state": state, "updated_at": datetime.now(UTC), "error": str(error)[:240]}))
            raise
        finally:
            self._locks.discard(key)

    async def import_csv(self, path: Path, request: ResearchSyncRequest) -> ResearchDataset:
        importer = TradingViewCsvImporter()
        symbol = request.symbol.upper().replace("/", "")
        start = _utc(request.start)
        end = _utc(request.end) if request.end is not None else None
        if end is not None and end < start:
            raise ProviderError("End timestamp precedes start timestamp.")
        imported = importer.import_file(path, symbol=symbol, timeframe=request.timeframe)
        # Keep CSV fallback semantics consistent with provider synchronization:
        # a request's interval bounds the rows admitted to the dataset.
        candles = tuple(
            candle
            for candle in imported
            if start <= candle.open_time and (end is None or candle.open_time <= end)
        )
        now = datetime.now(UTC)
        existing = self.repository.latest(importer.source, importer.provider, symbol, request.timeframe)
        dataset = existing or ResearchDataset(
            dataset_id=str(uuid.uuid4()), source=importer.source, provider=importer.provider,
            symbol=symbol, timeframe=request.timeframe, dataset_version=1,
            state=DatasetState.NORMALIZING, created_at=now, updated_at=now,
        )
        self.repository.save(dataset.model_copy(update={"state": DatasetState.NORMALIZING, "updated_at": now}))
        try:
            inserted = self.repository.append(dataset.dataset_id, candles)
        except ProviderError as error:
            self.repository.save(
                dataset.model_copy(
                    update={
                        "state": DatasetState.STALE,
                        "updated_at": datetime.now(UTC),
                        "error": str(error)[:240],
                    }
                )
            )
            raise
        values = _with_identity(self.repository.candles(dataset.dataset_id), symbol, request.timeframe)
        quality = _quality(values, request.timeframe, max(0, len(candles) - inserted))
        result = dataset.model_copy(update={"state": DatasetState.READY, "start_timestamp": values[0].open_time if values else None,
            "end_timestamp": values[-1].open_time if values else None, "candle_count": quality.candle_count,
            "quality_score": quality.quality_score, "duplicate_count": quality.duplicate_count,
            "gap_count": quality.gap_count, "last_downloaded_timestamp": values[-1].open_time if values else None,
            "last_verified_timestamp": now, "updated_at": now, "error": None})
        self.repository.save(result)
        return result

    async def sync_all(self, requests: tuple[ResearchSyncRequest, ...]) -> tuple[ResearchDataset, ...]:
        """Run configured research synchronizations sequentially and independently."""
        results: list[ResearchDataset] = []
        for request in requests:
            results.append(await self.sync(request))
        return tuple(results)


def _quality(candles: tuple[Candle, ...], timeframe: Timeframe, duplicates: int) -> DataQuality:
    gaps = 0
    for previous, current in zip(candles, candles[1:]):
        distance = int((current.open_time - previous.open_time).total_seconds())
        if distance > timeframe.seconds:
            gaps += max(1, distance // timeframe.seconds - 1)
    penalty = min(100, duplicates * 2 + gaps)
    return DataQuality(candle_count=len(candles), duplicate_count=duplicates, gap_count=gaps, quality_score=max(0, 100 - penalty))


def _with_identity(candles: tuple[Candle, ...], symbol: str, timeframe: Timeframe) -> tuple[Candle, ...]:
    return tuple(item.model_copy(update={"symbol": symbol, "timeframe": timeframe}) for item in candles)


def _dataset_from_row(row) -> ResearchDataset:
    return ResearchDataset(
        dataset_id=row["dataset_id"], source=row["source"], provider=row["provider"], symbol=row["symbol"],
        timeframe=Timeframe(row["timeframe"]), dataset_version=row["dataset_version"], state=DatasetState(row["state"]),
        start_timestamp=_parse_optional(row["start_timestamp"]), end_timestamp=_parse_optional(row["end_timestamp"]),
        candle_count=row["candle_count"], quality_score=row["quality_score"], duplicate_count=row["duplicate_count"],
        gap_count=row["gap_count"], last_downloaded_timestamp=_parse_optional(row["last_downloaded_timestamp"]),
        last_verified_timestamp=_parse_optional(row["last_verified_timestamp"]), created_at=_parse_time(row["created_at"]),
        updated_at=_parse_time(row["updated_at"]), error=row["error"],
    )


def _iso(value: datetime | None) -> str | None:
    return None if value is None else _utc(value).isoformat()


def _parse_optional(value: str | None) -> datetime | None:
    return None if not value else _parse_time(value)


def _parse_time(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return _utc(parsed)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
