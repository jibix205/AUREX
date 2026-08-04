from pathlib import Path
from zipfile import ZipFile


def test_deployment_zip_excludes_runtime_state_when_present():
    root = Path(__file__).resolve().parents[3]
    archive = root / "dist" / "aurex-paper-mvp.zip"
    assert archive.exists()
    with ZipFile(archive) as zip_file:
        names = tuple(zip_file.namelist())
    assert "pyproject.toml" in names
    assert any(name.startswith("src/") for name in names)
    assert any(name.startswith("tests/") for name in names)
    assert any(name.startswith("docs/") for name in names)
    assert any(name.startswith("scripts/") for name in names)
    assert "FAQ.md" in names
    forbidden_suffixes = (".db", ".sqlite", ".sqlite3", ".log", ".jsonl", ".pyc", ".pyo")
    assert not any(name.endswith(forbidden_suffixes) for name in names)
    assert not any("credential" in name.lower() or "secret" in name.lower() or "token" in name.lower() for name in names)
