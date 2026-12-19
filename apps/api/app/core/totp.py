"""Authenticator-app codes (TOTP, the standard Google/Microsoft Authenticator use).

The adviser's app and our server share a secret. Every 30 seconds both turn
the secret and the current time into the same 6-digit code. These functions
are pure (no database), so they're easy to test with real codes.
"""

import hmac
from datetime import datetime

import pyotp

ISSUER = "Casetrack"
# Accept the code for the previous and next 30-second window too, in case the
# phone's clock is slightly off.
ALLOWED_DRIFT_WINDOWS = 1


def generate_secret() -> str:
    return pyotp.random_base32()


def setup_uri(secret: str, email: str) -> str:
    """The link the frontend turns into a QR code for the app to scan."""
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=ISSUER)


def match_code(
    secret: str, code: str, now: datetime, last_used_step: int | None
) -> int | None:
    """Check a typed code. Returns its time step if it's valid, else None.

    The caller saves the returned step as `last_used_step`; any code from that
    step or earlier is refused, so each code works only once.
    """
    code = code.replace(" ", "")
    if len(code) != 6 or not code.isdigit():
        return None

    totp = pyotp.TOTP(secret)
    current_step = totp.timecode(now)
    for offset in range(-ALLOWED_DRIFT_WINDOWS, ALLOWED_DRIFT_WINDOWS + 1):
        step = current_step + offset
        if last_used_step is not None and step <= last_used_step:
            continue
        # compare_digest takes the same time whether codes match or not, so
        # response times can't be used to guess a code digit by digit.
        if hmac.compare_digest(totp.at(now, counter_offset=offset), code):
            return step
    return None
