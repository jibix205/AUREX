from pathlib import Path


REQUIRED_DOCS = (
    "README.md",
    "INSTALL.md",
    "WINDOWS_DEPLOYMENT.md",
    "MT5_SETUP.md",
    "TELEGRAM_SETUP.md",
    "RUNTIME_CONFIGURATION.md",
    "BACKUP.md",
    "RECOVERY.md",
    "CHANGELOG.md",
    "FAQ.md",
    "FINAL_STATUS.md",
)


def test_required_deployment_docs_exist():
    root = Path(__file__).resolve().parents[3]
    for name in REQUIRED_DOCS:
        path = root / name
        assert path.exists(), name
        assert path.read_text(encoding="utf-8").strip(), name


def test_final_status_separates_validation_boundaries():
    root = Path(__file__).resolve().parents[3]
    text = (root / "FINAL_STATUS.md").read_text(encoding="utf-8")
    for heading in (
        "## Fully Implemented and Deterministic-Tested",
        "## Paper Trading Validated",
        "## Requires Windows VPS Validation",
        "## Requires Telegram Token Validation",
        "## Requires MT5 Demo Validation",
        "## Requires Live Broker Validation",
        "## Deployment Checklist",
    ):
        assert heading in text
