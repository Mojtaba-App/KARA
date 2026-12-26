"""Typed errors shared by application startup and infrastructure."""


class KaraError(Exception):
    """Base class for expected, user-actionable application errors."""


class ConfigurationError(KaraError):
    """Raised when configuration cannot be safely read or written."""


class DatabaseInitializationError(KaraError):
    """Raised when the local database cannot be initialized or migrated."""


class PathResolutionError(KaraError):
    """Raised when a required platform application directory is unavailable."""
