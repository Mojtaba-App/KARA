"""Validated JSON configuration with non-destructive recovery."""

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from kara.core.errors import ConfigurationError


@dataclass(frozen=True, slots=True)
class AppConfig:
    """Small set of non-secret application-wide startup settings."""

    schema_version: int = 1
    log_level: str = "INFO"
    database_filename: str = "kara.sqlite3"


@dataclass(frozen=True, slots=True)
class ConfigLoadResult:
    """Configuration plus any recovery information for the startup UI/log."""

    config: AppConfig
    recovered: bool = False
    recovery_path: Path | None = None
    warning: str | None = None


class ConfigManager:
    """Read and atomically write a validated JSON configuration file."""

    _LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})
    _DATABASE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}\.sqlite3\Z")

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def load(self) -> ConfigLoadResult:
        """Load settings, preserving invalid data before using safe defaults."""
        if not self.path.exists():
            try:
                self.save(AppConfig())
                return ConfigLoadResult(config=AppConfig())
            except ConfigurationError:
                return ConfigLoadResult(
                    config=AppConfig(),
                    warning="Defaults are active, but the configuration file could not be saved.",
                )

        try:
            document = json.loads(self.path.read_text(encoding="utf-8"))
            return ConfigLoadResult(config=self._decode(document))
        except (OSError, UnicodeError, json.JSONDecodeError, ConfigurationError) as exc:
            recovery_path = self._preserve_invalid_file()
            if recovery_path is None and self.path.exists():
                return ConfigLoadResult(
                    config=AppConfig(),
                    recovered=True,
                    warning=(
                        "Invalid configuration was not overwritten because it could not be "
                        "preserved; defaults are active for this run."
                    ),
                )

            warning = "Invalid configuration was preserved and safe defaults are active."
            try:
                self.save(AppConfig())
            except ConfigurationError:
                warning += " Defaults could not be persisted."
            if recovery_path is not None:
                warning += f" Recovery copy: {recovery_path.name}."
            if isinstance(exc, OSError) and recovery_path is None:
                warning = "Configuration could not be read; safe defaults are active."
            return ConfigLoadResult(
                config=AppConfig(),
                recovered=True,
                recovery_path=recovery_path,
                warning=warning,
            )

    def save(self, config: AppConfig) -> None:
        """Validate and atomically persist non-secret application settings."""
        self._validate(config)
        temporary_path: Path | None = None
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            file_descriptor, temporary_name = tempfile.mkstemp(
                prefix=f".{self.path.name}.", suffix=".tmp", dir=self.path.parent
            )
            temporary_path = Path(temporary_name)
            with os.fdopen(file_descriptor, "w", encoding="utf-8", newline="\n") as stream:
                json.dump(asdict(config), stream, ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_path, self.path)
        except OSError as exc:
            if temporary_path is not None:
                try:
                    temporary_path.unlink(missing_ok=True)
                except OSError:
                    pass
            raise ConfigurationError("Could not safely save application configuration.") from exc

    @classmethod
    def _decode(cls, document: Any) -> AppConfig:
        if not isinstance(document, dict):
            raise ConfigurationError("Configuration root must be a JSON object.")
        if set(document) != {"schema_version", "log_level", "database_filename"}:
            raise ConfigurationError("Configuration keys are missing or unsupported.")

        config = AppConfig(
            schema_version=document["schema_version"],
            log_level=document["log_level"],
            database_filename=document["database_filename"],
        )
        cls._validate(config)
        return config

    @classmethod
    def _validate(cls, config: AppConfig) -> None:
        if type(config.schema_version) is not int or config.schema_version != 1:
            raise ConfigurationError("Unsupported configuration schema version.")
        if not isinstance(config.log_level, str) or config.log_level not in cls._LOG_LEVELS:
            raise ConfigurationError("Invalid logging level in configuration.")
        if (
            not isinstance(config.database_filename, str)
            or cls._DATABASE_NAME.fullmatch(config.database_filename) is None
        ):
            raise ConfigurationError("Database filename must be a safe local filename.")

    def _preserve_invalid_file(self) -> Path | None:
        """Move an invalid file aside instead of destroying its contents."""
        if not self.path.exists():
            return None
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        recovery_path = self.path.with_name(f"{self.path.name}.corrupt-{stamp}")
        try:
            self.path.replace(recovery_path)
        except OSError:
            return None
        return recovery_path
