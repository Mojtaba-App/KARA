"""Application-lock policy and password hashing tests."""

import pytest

from kara.domain.security import (
    LockValidationError,
    lockout_seconds,
    validate_idle_lock_minutes,
    validate_password,
)
from kara.infrastructure.security.passwords import Argon2PasswordHasher


def test_password_policy_rejects_short_or_blank_values() -> None:
    with pytest.raises(LockValidationError):
        validate_password("short")
    with pytest.raises(LockValidationError):
        validate_password("   ")
    assert validate_password("long-enough") == "long-enough"


def test_idle_lock_and_backoff_are_bounded() -> None:
    assert validate_idle_lock_minutes(0) == 0
    with pytest.raises(LockValidationError):
        validate_idle_lock_minutes(241)
    assert lockout_seconds(4) == 0
    assert lockout_seconds(5) == 30
    assert lockout_seconds(8) == 240


def test_argon2id_hash_verifies_and_rejects_wrong_secret() -> None:
    hasher = Argon2PasswordHasher()
    encoded = hasher.hash("correct-horse")

    assert encoded.startswith("$argon2id$")
    assert hasher.verify(encoded, "correct-horse")
    assert not hasher.verify(encoded, "wrong-horse")
    assert "correct-horse" not in encoded
