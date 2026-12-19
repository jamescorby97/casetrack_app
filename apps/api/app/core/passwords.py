"""Password rules, following NCSC (UK government) guidance.

- At least 12 characters and at most 128. Spaces are allowed, so passphrases
  like "three random words" work.
- No forced mix of symbols, numbers or capitals (NCSC advises against it).
- Very common passwords are rejected.

The common-password list (data/common_passwords.txt) is the NCSC "100k most
used passwords" list (from Have I Been Pwned), taken from the SecLists copy,
keeping only entries of 12-128 characters since shorter ones are rejected
anyway.
"""

from functools import lru_cache
from pathlib import Path

MIN_LENGTH = 12
MAX_LENGTH = 128

_COMMON_PASSWORDS_FILE = Path(__file__).parent / "data" / "common_passwords.txt"


@lru_cache
def _common_passwords() -> frozenset[str]:
    text = _COMMON_PASSWORDS_FILE.read_text(encoding="utf-8")
    return frozenset(line.strip().lower() for line in text.splitlines() if line.strip())


def password_problem(password: str) -> str | None:
    """Return why a password isn't allowed, or None if it's fine."""
    if len(password) < MIN_LENGTH:
        return f"Password must be at least {MIN_LENGTH} characters."
    if len(password) > MAX_LENGTH:
        return f"Password must be at most {MAX_LENGTH} characters."
    if password.strip().lower() in _common_passwords():
        return "This password is too common. Please choose a different one."
    return None
