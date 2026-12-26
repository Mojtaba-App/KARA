"""Argon2id password hashing through the maintained argon2-cffi package."""

from __future__ import annotations

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHash, VerificationError, VerifyMismatchError
from argon2.low_level import Type


class Argon2PasswordHasher:
    """Hash and verify secrets with Argon2id and encoded parameters."""

    def __init__(self) -> None:
        self._hasher = PasswordHasher(
            time_cost=2,
            memory_cost=19_456,
            parallelism=1,
            hash_len=32,
            salt_len=16,
            type=Type.ID,
        )

    def hash(self, secret: str) -> str:
        """Return an encoded Argon2id hash; the secret itself is never stored."""
        return self._hasher.hash(secret)

    def verify(self, encoded_hash: str, secret: str) -> bool:
        """Return whether the secret matches the stored hash."""
        try:
            return bool(self._hasher.verify(encoded_hash, secret))
        except (VerifyMismatchError, VerificationError, InvalidHash):
            return False
