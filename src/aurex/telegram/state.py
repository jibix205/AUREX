"""Persistent, bounded Telegram operator state with no credential storage."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock


def _now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class ActivityEntry:
    category: str
    level: str
    title: str
    detail: str
    occurred_at: str = field(default_factory=_now)
    reference: str | None = None


@dataclass
class TelegramChatState:
    chat_id: str
    dashboard_message_id: int | None = None
    conversation_message_id: int | None = None
    conversation_message_ids: list[int] = field(default_factory=list)
    current_page: str = "dashboard"
    previous_page: str | None = None
    selected_account: str | None = None
    selected_symbol: str | None = None
    selected_timeframe: str | None = None
    last_intent: str | None = None
    last_referenced_trade: str | None = None
    alert_preference: str = "normal"
    notification_level: str = "important"
    conversation_state: str = "idle"
    last_activity_time: str = field(default_factory=_now)
    silent: bool = False
    critical_only: bool = False
    trade_alerts: bool = False
    system_alerts: bool = True
    chart_alerts: bool = False
    daily_digest: bool = False
    context: dict[str, str] = field(default_factory=dict)
    activity: list[ActivityEntry] = field(default_factory=list)

    def touch(self) -> None:
        self.last_activity_time = _now()

    def navigate(self, page: str) -> None:
        if page != self.current_page:
            self.previous_page = self.current_page
            self.current_page = page
        self.touch()

    def add_activity(self, entry: ActivityEntry, limit: int = 50) -> None:
        self.activity.insert(0, entry)
        del self.activity[limit:]
        self.touch()


class TelegramStateRepository:
    """Small JSON repository used by the single Telegram operator process."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = RLock()
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def get(self, chat_id: str) -> TelegramChatState:
        with self._lock:
            payload = self._load().get(str(chat_id))
            if not payload:
                return TelegramChatState(chat_id=str(chat_id))
            activity = [ActivityEntry(**item) for item in payload.pop("activity", [])[-50:]]
            allowed = TelegramChatState.__dataclass_fields__
            clean = {key: value for key, value in payload.items() if key in allowed}
            return TelegramChatState(**clean, activity=activity)

    def save(self, state: TelegramChatState) -> TelegramChatState:
        with self._lock:
            state.touch()
            values = self._load()
            values[state.chat_id] = asdict(state)
            temporary = self.path.with_suffix(self.path.suffix + ".tmp")
            temporary.write_text(json.dumps(values, indent=2, sort_keys=True), encoding="utf-8")
            temporary.replace(self.path)
            return state

    def all(self) -> tuple[TelegramChatState, ...]:
        with self._lock:
            return tuple(self.get(chat_id) for chat_id in self._load())

    def _load(self) -> dict[str, dict[str, object]]:
        if not self.path.exists():
            return {}
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}
