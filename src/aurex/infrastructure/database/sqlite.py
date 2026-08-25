"""Portable SQLite operational-memory storage with explicit schema migration."""

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from aurex.core.events import DomainEvent

_SCHEMA_VERSION = 2


class SQLiteDatabase:
    """Owns SQLite connections and applies the initial portable schema."""

    def __init__(self, path: Path) -> None:
        self._path = path

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        """Yield a transaction-capable connection with required SQLite pragmas."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self._path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def migrate(self) -> None:
        """Create or upgrade the portable operational and research schema."""
        with self.connection() as connection:
            connection.execute("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY)")
            installed = {row["version"] for row in connection.execute("SELECT version FROM schema_migrations")}
            if 1 not in installed:
                connection.executescript(
                    """
                    CREATE TABLE event_audit (
                        event_id TEXT PRIMARY KEY,
                        event_type TEXT NOT NULL,
                        occurred_at TEXT NOT NULL,
                        correlation_id TEXT NOT NULL,
                        causation_id TEXT,
                        account_id TEXT NOT NULL DEFAULT '',
                        event_version INTEGER NOT NULL,
                        payload_json TEXT NOT NULL
                    );
                    CREATE INDEX idx_event_audit_account_time ON event_audit(account_id, occurred_at);
                    CREATE INDEX idx_event_audit_type_time ON event_audit(event_type, occurred_at);
                    CREATE TABLE knowledge_records (
                        record_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        category TEXT NOT NULL,
                        knowledge_key TEXT NOT NULL,
                        account_id TEXT NOT NULL DEFAULT '',
                        source_event_id TEXT,
                        observed_at TEXT NOT NULL,
                        payload_json TEXT NOT NULL,
                        UNIQUE(category, knowledge_key, account_id)
                    );
                    CREATE INDEX idx_knowledge_category_account ON knowledge_records(category, account_id);
                    """
                )
                connection.execute("INSERT INTO schema_migrations(version) VALUES (1)")
                installed.add(1)
            # Re-run the idempotent CREATE statements only when a database
            # recorded migration 2 before a process finished creating tables.
            if 2 not in installed or not _research_schema_present(connection):
                connection.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS research_datasets (
                        dataset_id TEXT PRIMARY KEY,
                        source TEXT NOT NULL,
                        provider TEXT NOT NULL,
                        symbol TEXT NOT NULL,
                        timeframe TEXT NOT NULL,
                        dataset_version INTEGER NOT NULL,
                        state TEXT NOT NULL,
                        start_timestamp TEXT,
                        end_timestamp TEXT,
                        candle_count INTEGER NOT NULL DEFAULT 0,
                        quality_score REAL NOT NULL DEFAULT 0,
                        duplicate_count INTEGER NOT NULL DEFAULT 0,
                        gap_count INTEGER NOT NULL DEFAULT 0,
                        last_downloaded_timestamp TEXT,
                        last_verified_timestamp TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        error TEXT,
                        UNIQUE(source, provider, symbol, timeframe, dataset_version)
                    );
                    CREATE INDEX IF NOT EXISTS idx_research_datasets_lookup
                        ON research_datasets(source, provider, symbol, timeframe, updated_at);
                    CREATE TABLE IF NOT EXISTS research_candles (
                        dataset_id TEXT NOT NULL REFERENCES research_datasets(dataset_id) ON DELETE CASCADE,
                        open_time TEXT NOT NULL,
                        open TEXT NOT NULL,
                        high TEXT NOT NULL,
                        low TEXT NOT NULL,
                        close TEXT NOT NULL,
                        volume TEXT NOT NULL,
                        PRIMARY KEY(dataset_id, open_time)
                    );
                    CREATE INDEX IF NOT EXISTS idx_research_candles_time
                        ON research_candles(dataset_id, open_time);
                    CREATE TABLE IF NOT EXISTS research_corrections (
                        correction_id INTEGER PRIMARY KEY AUTOINCREMENT,
                        dataset_id TEXT NOT NULL REFERENCES research_datasets(dataset_id) ON DELETE CASCADE,
                        open_time TEXT NOT NULL,
                        existing_ohlcv TEXT NOT NULL,
                        incoming_ohlcv TEXT NOT NULL,
                        detected_at TEXT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_research_corrections_dataset
                        ON research_corrections(dataset_id, detected_at);
                    """
                )
                if 2 not in installed:
                    connection.execute("INSERT INTO schema_migrations(version) VALUES (2)")


def _research_schema_present(connection: sqlite3.Connection) -> bool:
    names = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name IN (?, ?, ?)",
            ("research_datasets", "research_candles", "research_corrections"),
        )
    }
    return names == {"research_datasets", "research_candles", "research_corrections"}


class KnowledgeBaseRepository:
    """Append-only event audit and queryable latest operational knowledge."""

    def __init__(self, database: SQLiteDatabase) -> None:
        self._database = database

    def record_event(self, event: DomainEvent) -> None:
        """Persist one immutable event; duplicate event IDs are ignored idempotently."""
        with self._database.connection() as connection:
            connection.execute(
                """INSERT OR IGNORE INTO event_audit
                (event_id,event_type,occurred_at,correlation_id,causation_id,account_id,event_version,payload_json)
                VALUES (?,?,?,?,?,?,?,?)""",
                (event.event_id, event.event_type, event.occurred_at.isoformat(), event.correlation_id,
                 event.causation_id, event.account_id or '', event.version, json.dumps(event.payload, sort_keys=True)),
            )

    def upsert_knowledge(
        self, category: str, knowledge_key: str, payload: dict[str, Any], observed_at: datetime,
        account_id: str | None = None, source_event_id: str | None = None,
    ) -> None:
        """Store the latest queryable state for one scoped knowledge key."""
        with self._database.connection() as connection:
            connection.execute(
                """INSERT INTO knowledge_records
                (category,knowledge_key,account_id,source_event_id,observed_at,payload_json)
                VALUES (?,?,?,?,?,?)
                ON CONFLICT(category,knowledge_key,account_id) DO UPDATE SET
                source_event_id=excluded.source_event_id, observed_at=excluded.observed_at,
                payload_json=excluded.payload_json""",
                (category, knowledge_key, account_id or '', source_event_id, observed_at.isoformat(),
                 json.dumps(payload, sort_keys=True)),
            )

    def list_knowledge(self, category: str, account_id: str | None = None) -> list[dict[str, Any]]:
        """Read immutable category records in observation order without broker access."""
        with self._database.connection() as connection:
            rows = connection.execute("SELECT payload_json FROM knowledge_records WHERE category=? AND account_id=? ORDER BY observed_at", (category, account_id or "")).fetchall()
        return [json.loads(row["payload_json"]) for row in rows]

    def get_knowledge(self, category: str, knowledge_key: str, account_id: str | None = None) -> dict[str, Any] | None:
        """Retrieve the latest scoped knowledge payload."""
        with self._database.connection() as connection:
            row = connection.execute(
                """SELECT payload_json FROM knowledge_records WHERE category=? AND knowledge_key=?
                AND account_id = ?""", (category, knowledge_key, account_id or ''),
            ).fetchone()
        return None if row is None else json.loads(row["payload_json"])


class KnowledgeProjection:
    """Event subscriber that turns all important events into auditable knowledge."""

    def __init__(self, repository: KnowledgeBaseRepository) -> None:
        self._repository = repository

    async def handle(self, event: DomainEvent) -> None:
        """Persist audit event and an event-keyed structured knowledge projection."""
        self._repository.record_event(event)
        self._repository.upsert_knowledge(
            category="event_summary", knowledge_key=event.event_id, payload={"event_type": event.event_type, **event.payload},
            observed_at=event.occurred_at, account_id=event.account_id, source_event_id=event.event_id,
        )
