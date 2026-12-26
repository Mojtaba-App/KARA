"""Bounded application logging with idempotent file-handler setup."""

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_SECRET_PATTERN = re.compile(
    r"(?i)(password|passwd|recovery(?:[_-]?code)?|secret|api[_-]?key|authorization)\s*[:=]\s*\S+"
)


class RedactingFilter(logging.Filter):
    """Remove credential-like values from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = _SECRET_PATTERN.sub(r"\1=[redacted]", message)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


class _ManagedRotatingFileHandler(RotatingFileHandler):
    """Marker type used to replace only handlers installed by this module."""


def configure_logging(
    log_dir: Path,
    level: str = "INFO",
    *,
    max_bytes: int = 1_000_000,
    backup_count: int = 5,
) -> logging.Logger:
    """Configure the KARA logger without accumulating duplicate handlers."""
    numeric_level = logging.getLevelName(level)
    if not isinstance(numeric_level, int):
        raise ValueError("Unsupported logging level.")

    directory = Path(log_dir)
    directory.mkdir(parents=True, exist_ok=True)
    log_path = directory / "kara.log"
    logger = logging.getLogger("kara")
    logger.setLevel(numeric_level)
    logger.propagate = False

    for handler in tuple(logger.handlers):
        if not isinstance(handler, _ManagedRotatingFileHandler):
            continue
        if Path(handler.baseFilename) == log_path.resolve():
            handler.setLevel(numeric_level)
            return logger
        logger.removeHandler(handler)
        handler.close()

    handler = _ManagedRotatingFileHandler(
        log_path,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
        delay=True,
    )
    handler.setLevel(numeric_level)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    handler.addFilter(RedactingFilter())
    logger.addHandler(handler)
    return logger
