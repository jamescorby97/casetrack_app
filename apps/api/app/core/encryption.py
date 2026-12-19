"""Encrypting small secrets before they go in the database.

Used for advisers' 2FA secrets: unlike passwords, we need the original value
back to check codes, so they're encrypted (reversible with the key) rather
than hashed. Fernet (from the `cryptography` library) also detects tampering:
a changed value fails to decrypt instead of giving wrong data.
"""

from functools import lru_cache

from cryptography.fernet import Fernet

from app.core.config import get_settings


@lru_cache
def _fernet() -> Fernet:
    return Fernet(get_settings().totp_encryption_key.get_secret_value())


def encrypt(plain_text: str) -> str:
    return _fernet().encrypt(plain_text.encode()).decode()


def decrypt(encrypted: str) -> str:
    """Raises cryptography.fernet.InvalidToken if the value was tampered with
    or encrypted with a different key."""
    return _fernet().decrypt(encrypted.encode()).decode()
