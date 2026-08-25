import sys
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from aurex.infrastructure.broker.gateway import OfficialMT5Gateway


def test_official_gateway_pins_initialize_calls_to_terminal_path(monkeypatch, tmp_path):
    calls = []

    def initialize(**values):
        calls.append(values)
        return True

    monkeypatch.setitem(sys.modules, "MetaTrader5", SimpleNamespace(initialize=initialize))
    terminal = tmp_path / "terminal64.exe"
    gateway = OfficialMT5Gateway(terminal)

    assert gateway.initialize()
    assert gateway.initialize_account(123, "secret", "Demo-Server")
    assert calls == [
        {"path": str(terminal), "timeout": 120_000},
        {"login": 123, "password": "secret", "server": "Demo-Server", "path": str(terminal), "timeout": 120_000},
    ]


def test_history_deals_tolerates_broker_clock_ahead_of_utc(monkeypatch):
    calls = []

    def history_deals_get(started_at, ended_at):
        calls.append((started_at, ended_at))
        return []

    monkeypatch.setitem(
        sys.modules,
        "MetaTrader5",
        SimpleNamespace(history_deals_get=history_deals_get),
    )
    gateway = OfficialMT5Gateway()
    gateway.history_deals(datetime.now(UTC) + timedelta(hours=3))

    started_at, ended_at = calls[0]
    now = datetime.now(UTC)
    assert started_at < now
    assert ended_at > now + timedelta(hours=23)
