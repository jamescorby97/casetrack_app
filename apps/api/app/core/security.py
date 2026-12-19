"""Password hashing with Argon2id (via pwdlib).

We never store passwords, only hashes. A hash can be checked against a typed
password but can't be turned back into the password. Each hash includes a
random salt, so two people with the same password get different hashes.
"""

from dataclasses import dataclass

from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

# pwdlib's recommended setup: Argon2id with current recommended settings.
_hasher = PasswordHash.recommended()


@dataclass(frozen=True)
class PasswordCheck:
    valid: bool
    # Set when the password is correct but its hash used older, weaker
    # settings. Save it over the old hash so it's upgraded on next login.
    new_hash: str | None = None


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def check_password(password: str, stored_hash: str) -> PasswordCheck:
    try:
        valid, new_hash = _hasher.verify_and_update(password, stored_hash)
    except UnknownHashError:
        # Not a hash we recognise (corrupt or empty): treat as a wrong password
        # rather than crashing the login.
        return PasswordCheck(valid=False)
    return PasswordCheck(valid=valid, new_hash=new_hash if valid else None)
