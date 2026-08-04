"""JSON configuration loading and profile resolution without side effects."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from aurex.core.config.models import ApplicationConfiguration, ProfileConfiguration
from aurex.core.exceptions import ConfigurationError


class ConfigurationManager:
    """Loads validated base settings and named profile overlays from disk."""

    def __init__(self, config_directory: Path) -> None:
        self._config_directory = config_directory
        self._profiles_directory = config_directory / "profiles"

    def load_base(self) -> ApplicationConfiguration:
        """Load and validate the project base configuration."""
        return ApplicationConfiguration.model_validate(self._read_json(self._config_directory / "base.json"))

    def load_profile(self, name: str) -> ProfileConfiguration:
        """Load one named profile; profile names cannot traverse directories."""
        if not name or Path(name).name != name:
            raise ConfigurationError("Profile name must be a simple file name.")
        profile = ProfileConfiguration.model_validate(self._read_json(self._profiles_directory / f"{name}.json"))
        if profile.profile_name != name:
            raise ConfigurationError(f"Profile file name and profile_name differ: {name!r}.")
        return profile

    def load_active_profile(self) -> ProfileConfiguration:
        """Resolve the profile selected by the validated base configuration."""
        return self.load_profile(self.load_base().active_profile)

    def list_profiles(self) -> list[str]:
        """Return valid profile candidates in stable order."""
        if not self._profiles_directory.exists():
            return []
        return sorted(path.stem for path in self._profiles_directory.glob("*.json"))

    def resolved_settings(self, profile_name: str | None = None) -> dict[str, Any]:
        """Return a deep-merged base configuration plus an explicit profile overlay."""
        base = self.load_base().model_dump(mode="json")
        profile = self.load_profile(profile_name or base["active_profile"])
        return self._deep_merge(base, profile.overrides)

    @staticmethod
    def _read_json(path: Path) -> dict[str, Any]:
        try:
            with path.open("r", encoding="utf-8") as file:
                payload: Any = json.load(file)
        except FileNotFoundError as error:
            raise ConfigurationError(f"Configuration file was not found: {path}") from error
        except json.JSONDecodeError as error:
            raise ConfigurationError(f"Configuration file contains invalid JSON: {path}") from error
        if not isinstance(payload, dict):
            raise ConfigurationError(f"Configuration root must be an object: {path}")
        return payload

    @classmethod
    def _deep_merge(cls, base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
        result = dict(base)
        for key, value in override.items():
            current = result.get(key)
            result[key] = cls._deep_merge(current, value) if isinstance(current, Mapping) and isinstance(value, Mapping) else value
        return result
