"""Guest credentials and DM PIN hashing. Only hashes are ever stored."""

import asyncio
import hashlib
import hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import Settings


def new_secret() -> str:
    """256 bits of CSPRNG output: a guest session token or a recovery code."""
    return secrets.token_urlsafe(32)


def hash_secret(secret_key: str, value: str) -> str:
    """Keyed hash for high-entropy credentials; lookup by hash needs a deterministic digest."""
    return hmac.new(secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()


class PinHasher:
    """Argon2id for the low-entropy DM PIN; runs off the event loop because it is CPU-heavy."""

    def __init__(self, settings: Settings) -> None:
        self._hasher = PasswordHasher(
            time_cost=settings.argon2_time_cost,
            memory_cost=settings.argon2_memory_kib,
            parallelism=1,
        )

    async def hash(self, pin: str) -> str:
        return await asyncio.to_thread(self._hasher.hash, pin)

    async def verify(self, pin_hash: str, pin: str) -> bool:
        try:
            return await asyncio.to_thread(self._hasher.verify, pin_hash, pin)
        except (VerifyMismatchError, InvalidHashError):
            return False
