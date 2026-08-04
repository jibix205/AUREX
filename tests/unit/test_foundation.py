from datetime import UTC

from aurex.bootstrap import ApplicationBootstrap
from aurex.core.enums import AssetClass, OperatingMode
from aurex.core.utilities.clock import UtcClock


def test_clock_is_utc_aware() -> None:
    assert UtcClock.now().tzinfo == UTC


def test_bootstrap_is_non_trading() -> None:
    context = ApplicationBootstrap().run()
    assert context.profile == "demo"
    assert context.correlation_id


def test_shared_enums_have_stable_values() -> None:
    assert OperatingMode.DEMO == "demo"
    assert AssetClass.CRYPTO == "crypto"
