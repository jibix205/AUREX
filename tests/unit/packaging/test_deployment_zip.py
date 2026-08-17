from pathlib import Path
from zipfile import ZipFile

from scripts.build_release import build_source_archive


def test_deployment_zip_excludes_runtime_state(tmp_path):
    root = Path(__file__).resolve().parents[3]
    archive = build_source_archive(root, tmp_path / "aurex-paper-mvp.zip")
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
