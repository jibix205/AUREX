"""Runtime environment loading without logging secret values."""
from pathlib import Path


class EnvSecretProvider:
    """SecretProvider-compatible adapter over process env plus optional .env file."""

    def __init__(self, values: dict[str, str]) -> None:
        self.values = values

    @classmethod
    def from_file(cls, path: Path) -> "EnvSecretProvider":
        values: dict[str, str] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                values[key.strip()] = value.strip().strip('"').strip("'")
        return cls(values)

    def retrieve(self, key: str) -> str | None:
        return self.values.get(key)

    def get_secret(self, key: str) -> str | None:
        return self.retrieve(key)

    def has_secret(self, key: str) -> bool:
        return bool(self.retrieve(key))


def env_list(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(item.strip() for item in value.split(",") if item.strip())
