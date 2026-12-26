"""Rotating logging setup tests."""

import logging
from pathlib import Path

from kara.infrastructure.logging_setup import configure_logging


def test_logging_writes_utf8_and_reconfiguration_does_not_duplicate(tmp_path: Path) -> None:
    logger = configure_logging(tmp_path, max_bytes=2048, backup_count=2)
    configure_logging(tmp_path, max_bytes=2048, backup_count=2)

    logger.info("foundation-marker فارسی")
    for handler in logger.handlers:
        handler.flush()

    content = (tmp_path / "kara.log").read_text(encoding="utf-8")
    assert content.count("foundation-marker فارسی") == 1


def test_log_file_rotates_and_retains_a_bounded_backup(tmp_path: Path) -> None:
    logger = configure_logging(tmp_path, max_bytes=256, backup_count=1)

    for index in range(20):
        logger.info("rotation-entry-%02d-%s", index, "x" * 80)
    for handler in logger.handlers:
        handler.flush()

    assert (tmp_path / "kara.log").is_file()
    assert (tmp_path / "kara.log.1").is_file()
    assert not (tmp_path / "kara.log.2").exists()


def test_unsupported_level_is_rejected(tmp_path: Path) -> None:
    try:
        configure_logging(tmp_path, "VERBOSE")
    except ValueError as exc:
        assert "Unsupported logging level" in str(exc)
    else:
        raise AssertionError("Expected an unsupported level to fail validation.")


def teardown_module() -> None:
    """Close handlers left by tests so temporary directories can be removed."""
    logger = logging.getLogger("kara")
    for handler in tuple(logger.handlers):
        if handler.__class__.__name__ == "_ManagedRotatingFileHandler":
            logger.removeHandler(handler)
            handler.close()
