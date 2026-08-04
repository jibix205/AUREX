import json
from pathlib import Path

import pytest

from aurex.core.config import ConfigurationManager
from aurex.core.enums import OperatingMode
from aurex.core.exceptions import ConfigurationError


def write_json(path: Path, content: dict[str, object]) -> None:
    path.write_text(json.dumps(content), encoding="utf-8")


def make_config_tree(tmp_path: Path) -> Path:
    config = tmp_path / "config"
    profiles = config / "profiles"
    profiles.mkdir(parents=True)
    write_json(
        config / "base.json",
        {
            "application_name": "Test",
            "schema_version": 1,
            "environment": "test",
            "active_profile": "demo",
            "accounts": [],
            "plugin_settings": {"nested": {"base": True}},
            "event_settings": {"enabled": True, "queue_capacity": 10},
        },
    )
    write_json(
        profiles / "demo.json",
        {
            "profile_name": "demo",
            "description": "test",
            "mode": "paper_trading",
            "enabled": True,
            "overrides": {"plugin_settings": {"nested": {"profile": True}}},
        },
    )
    return config


def test_loads_validated_active_profile_and_deep_merges(tmp_path: Path) -> None:
    manager = ConfigurationManager(make_config_tree(tmp_path))
    assert manager.load_active_profile().mode is OperatingMode.PAPER_TRADING
    assert manager.resolved_settings()["plugin_settings"]["nested"] == {"base": True, "profile": True}


def test_rejects_profile_path_traversal(tmp_path: Path) -> None:
    manager = ConfigurationManager(make_config_tree(tmp_path))
    with pytest.raises(ConfigurationError):
        manager.load_profile("../secret")


def test_rejects_unknown_base_keys(tmp_path: Path) -> None:
    config = make_config_tree(tmp_path)
    payload = json.loads((config / "base.json").read_text(encoding="utf-8"))
    payload["unexpected"] = "not allowed"
    write_json(config / "base.json", payload)
    with pytest.raises(Exception):
        ConfigurationManager(config).load_base()
