"""Configuration validation and recovery tests."""

import json
from pathlib import Path

from kara.core.config import AppConfig, ConfigManager


def test_missing_config_uses_and_persists_defaults(tmp_path: Path) -> None:
    manager = ConfigManager(tmp_path / "config.json")

    result = manager.load()

    assert result.config == AppConfig()
    assert result.recovered is False
    assert json.loads(manager.path.read_text(encoding="utf-8")) == {
        "schema_version": 1,
        "log_level": "INFO",
        "database_filename": "kara.sqlite3",
    }


def test_invalid_json_is_preserved_before_defaults_are_written(tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    config_path.write_text("{not valid json", encoding="utf-8")

    result = ConfigManager(config_path).load()

    assert result.config == AppConfig()
    assert result.recovered is True
    assert result.recovery_path is not None
    assert result.recovery_path.read_text(encoding="utf-8") == "{not valid json"
    assert json.loads(config_path.read_text(encoding="utf-8"))["schema_version"] == 1


def test_unsafe_database_path_is_rejected_and_preserved(tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    invalid_document = {
        "schema_version": 1,
        "log_level": "INFO",
        "database_filename": "../outside.sqlite3",
    }
    config_path.write_text(json.dumps(invalid_document), encoding="utf-8")

    result = ConfigManager(config_path).load()

    assert result.recovered is True
    assert result.config.database_filename == "kara.sqlite3"
    assert result.recovery_path is not None
    assert json.loads(result.recovery_path.read_text(encoding="utf-8")) == invalid_document
