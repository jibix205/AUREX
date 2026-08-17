"""Create a deterministic, secret-free AUREX source archive."""

from __future__ import annotations

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT_FILES = (
    ".env.example",
    ".gitignore",
    "BACKUP.md",
    "CHANGELOG.md",
    "FAQ.md",
    "FINAL_STATUS.md",
    "INSTALL.md",
    "MT5_SETUP.md",
    "README.md",
    "RECOVERY.md",
    "RUNTIME_CONFIGURATION.md",
    "TELEGRAM_SETUP.md",
    "WINDOWS_DEPLOYMENT.md",
    "pyproject.toml",
)
SOURCE_DIRECTORIES = ("config", "docs", "scripts", "src", "tests", "screenshots")
PRIVATE_PATHS = {
    "config/profiles/live.json",
    "config/runtime_profile.json",
    "config/runtime_profile_audit.jsonl",
}
FORBIDDEN_SUFFIXES = (".db", ".db-shm", ".db-wal", ".log", ".pyc", ".pyo", ".sqlite", ".sqlite3")


def included(path: Path, root: Path) -> bool:
    relative = path.relative_to(root).as_posix()
    lowered = relative.lower()
    if relative in PRIVATE_PATHS or relative.startswith("config/history/"):
        return False
    if "__pycache__" in path.parts or path.suffix.lower() in FORBIDDEN_SUFFIXES:
        return False
    return not any(word in lowered for word in ("credential", "secret", "token"))


def source_files(root: Path) -> tuple[Path, ...]:
    files = [root / name for name in ROOT_FILES if (root / name).is_file()]
    for directory in SOURCE_DIRECTORIES:
        candidate = root / directory
        if candidate.is_dir():
            files.extend(path for path in candidate.rglob("*") if path.is_file())
    return tuple(sorted({path for path in files if included(path, root)}))


def build_source_archive(root: Path, output: Path) -> Path:
    root = root.resolve()
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".tmp")
    with ZipFile(temporary, "w", ZIP_DEFLATED, compresslevel=9) as archive:
        for path in source_files(root):
            info = ZipInfo(path.relative_to(root).as_posix(), date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, path.read_bytes())
    temporary.replace(output)
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("dist/aurex-paper-mvp.zip"),
        help="Archive path relative to the repository root.",
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = args.output if args.output.is_absolute() else root / args.output
    archive = build_source_archive(root, output)
    print(f"AUREX source archive: {archive} ({archive.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
