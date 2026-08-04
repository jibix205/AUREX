from pathlib import Path


REQUIRED_SCRIPTS = (
    "install.ps1",
    "run_runtime.ps1",
    "stop_runtime.ps1",
    "backup.ps1",
    "restore.ps1",
    "register_task_scheduler.ps1",
    "setup_nssm_service.ps1",
    "validate_environment.ps1",
)


def test_required_windows_operation_scripts_exist():
    root = Path(__file__).resolve().parents[3]
    for script in REQUIRED_SCRIPTS:
        path = root / "scripts" / script
        assert path.exists(), script
        assert path.read_text(encoding="utf-8").strip()


def test_operation_scripts_do_not_embed_deployment_secrets():
    root = Path(__file__).resolve().parents[3]
    forbidden = ("bot_token", "password =", "account_number", "chat_id", "api_key", "secret =")
    for script in REQUIRED_SCRIPTS:
        text = (root / "scripts" / script).read_text(encoding="utf-8").lower()
        assert not any(pattern in text for pattern in forbidden), script
