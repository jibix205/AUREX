from decimal import Decimal
from pathlib import Path

import pytest

from aurex.market.models import Timeframe
from aurex.notifications import NotificationConfiguration
from aurex.risk import RiskPolicy
from aurex.runtime.profile import RuntimeProfileConfiguration
from aurex.runtime.profile_service import RuntimeProfileService
from aurex.runtime.profile_store import RuntimeProfileStore


def profile() -> RuntimeProfileConfiguration:
    return RuntimeProfileConfiguration(
        runtime_mode="paper",
        account_id="demo",
        broker="broker",
        server="server",
        profile_name="paper",
        enabled_symbols=("XAUUSDC",),
        enabled_timeframes=(Timeframe.M5,),
        enabled_strategy_plugins=("gold_trend",),
        risk_policy=RiskPolicy(risk_per_trade_percent=Decimal("1")),
        trading_schedule={},
        news_filter={},
        market_polling_interval=1,
        structure_update_interval=1,
        strategy_evaluation_interval=1,
        health_check_interval=1,
        recovery_settings={},
        logging_level="INFO",
        notification_configuration=NotificationConfiguration(),
    )


def test_profile_service_preview_save_history_rollback_export_import_and_audit(tmp_path: Path):
    store = RuntimeProfileStore(tmp_path / "runtime_profile.json")
    service = RuntimeProfileService(store)
    original = profile()
    store.save(original)
    preview = service.preview(original, {"runtime_mode": "demo"})
    assert preview.runtime_mode == "demo"
    saved = service.update(original, {"runtime_mode": "demo"})
    assert saved.runtime_mode == "demo"
    assert service.history()
    rolled_back = service.rollback(service.history()[0][0])
    assert rolled_back.runtime_mode == "paper"
    exported = service.export_profile(rolled_back)
    imported = service.import_profile(exported)
    assert imported.profile_name == "paper"
    assert tuple(item["action"] for item in service.audit_history())


def test_profile_service_rejects_secret_like_fields(tmp_path: Path):
    service = RuntimeProfileService(RuntimeProfileStore(tmp_path / "runtime_profile.json"))
    with pytest.raises(ValueError):
        service.import_profile({**profile().model_dump(mode="json"), "mt5_password": "never"})
