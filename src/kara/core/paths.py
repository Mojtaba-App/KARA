"""Platform-specific application locations resolved through Qt."""

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QStandardPaths

from kara.core.errors import PathResolutionError


@dataclass(frozen=True, slots=True)
class AppPaths:
    """Writable locations owned by the current OS user."""

    config_dir: Path
    data_dir: Path
    log_dir: Path

    @classmethod
    def from_qt(cls) -> "AppPaths":
        """Resolve application directories using Qt's cross-platform policy."""
        config_value = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppConfigLocation
        )
        data_value = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.AppLocalDataLocation
        )
        if not config_value or not data_value:
            raise PathResolutionError("Qt could not resolve application storage directories.")

        data_dir = Path(data_value)
        return cls(
            config_dir=Path(config_value),
            data_dir=data_dir,
            log_dir=data_dir / "logs",
        )

    @property
    def config_file(self) -> Path:
        """Return the structured JSON configuration path."""
        return self.config_dir / "config.json"

    def ensure_directories(self) -> None:
        """Create the required application-owned directories."""
        try:
            for directory in (self.config_dir, self.data_dir, self.log_dir):
                directory.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise PathResolutionError("Could not create an application storage directory.") from exc
