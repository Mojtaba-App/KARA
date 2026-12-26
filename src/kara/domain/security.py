"""Application-lock password rules and encryption decision constants."""

from __future__ import annotations

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
MAX_FAILED_ATTEMPTS = 5
BASE_LOCKOUT_SECONDS = 30
MAX_LOCKOUT_SECONDS = 900
MIN_IDLE_LOCK_MINUTES = 0
MAX_IDLE_LOCK_MINUTES = 240
ENCRYPTION_DECISION = "deferred"
ENCRYPTION_DECISION_REASON = (
    "رمزنگاری پایگاه در این نسخه اضافه نشده است. قفل برنامه فقط کنترل دسترسی "
    "رابط کاربری است و فایل SQLite را رمز نمی‌کند. حفاظت فعلی به حساب ویندوز "
    "و رمزگذاری دیسک وابسته است."
)


class LockValidationError(ValueError):
    """Raised when a lock password or setting violates policy."""


class LockoutError(LockValidationError):
    """Raised when unlock is temporarily refused after repeated failures."""


def validate_password(password: str) -> str:
    """Return a password that meets the local lock policy."""
    if not isinstance(password, str):
        raise LockValidationError("گذرواژه باید متن باشد.")
    if password != password.strip() or not password:
        raise LockValidationError("گذرواژه نمی‌تواند خالی باشد.")
    if not MIN_PASSWORD_LENGTH <= len(password) <= MAX_PASSWORD_LENGTH:
        raise LockValidationError("گذرواژه باید بین ۸ و ۱۲۸ نویسه باشد.")
    return password


def validate_idle_lock_minutes(value: int) -> int:
    """Return a bounded idle-lock interval; zero disables idle locking."""
    if type(value) is not int or not MIN_IDLE_LOCK_MINUTES <= value <= MAX_IDLE_LOCK_MINUTES:
        raise LockValidationError("قفل بی‌کاری باید بین ۰ و ۲۴۰ دقیقه باشد.")
    return value


def lockout_seconds(failed_attempts: int) -> int:
    """Return backoff seconds after the configured failure threshold."""
    if failed_attempts < MAX_FAILED_ATTEMPTS:
        return 0
    extra = failed_attempts - MAX_FAILED_ATTEMPTS
    delay = BASE_LOCKOUT_SECONDS * (2**extra)
    return delay if delay < MAX_LOCKOUT_SECONDS else MAX_LOCKOUT_SECONDS
