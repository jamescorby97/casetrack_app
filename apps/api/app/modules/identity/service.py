"""Business rules for firms and advisers.

Other modules must use the functions here, never the identity models directly.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BadRequest, Conflict, InvalidInput
from app.core.passwords import password_problem
from app.core.security import check_password, hash_password
from app.modules.identity.models import Adviser, AdviserSession, Firm

# Capitals and digits without look-alikes (no 0/O, 1/I/L), so codes are easy
# to read out and type. 31 characters ** 12 is about 10^18 possible codes.
INVITE_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
INVITE_CODE_LENGTH = 12


def generate_invite_code() -> str:
    return "".join(
        secrets.choice(INVITE_CODE_ALPHABET) for _ in range(INVITE_CODE_LENGTH)
    )


def normalise_invite_code(code: str) -> str:
    """Ignore case, spaces and dashes, so `abcd-efgh-jkmn` matches ABCDEFGHJKMN."""
    return code.replace(" ", "").replace("-", "").upper()


def normalise_email(email: str) -> str:
    return email.strip().lower()


def sign_up_new_firm(
    db: Session, *, firm_name: str, email: str, full_name: str, password: str
) -> Adviser:
    """Create a firm and its first adviser."""
    _check_password(password)
    firm = Firm(name=firm_name.strip(), invite_code=generate_invite_code())
    db.add(firm)
    db.flush()
    # If the email is taken this raises, and the whole request (firm included)
    # is rolled back by the per-request transaction.
    return _create_adviser(
        db, firm=firm, email=email, full_name=full_name, password=password
    )


def sign_up_with_invite(
    db: Session, *, invite_code: str, email: str, full_name: str, password: str
) -> Adviser:
    """Create an adviser in the firm that owns this invite code."""
    _check_password(password)
    firm = db.scalar(
        select(Firm).where(Firm.invite_code == normalise_invite_code(invite_code))
    )
    if firm is None:
        raise BadRequest("Invite code not recognised.")
    return _create_adviser(
        db, firm=firm, email=email, full_name=full_name, password=password
    )


def _check_password(password: str) -> None:
    if problem := password_problem(password):
        raise InvalidInput(problem)


def _create_adviser(
    db: Session, *, firm: Firm, email: str, full_name: str, password: str
) -> Adviser:
    adviser = Adviser(
        firm=firm,
        email=normalise_email(email),
        full_name=full_name.strip(),
        password_hash=hash_password(password),
    )
    db.add(adviser)
    try:
        # Rely on the database's unique constraint rather than checking first:
        # a check-then-insert could let two simultaneous sign-ups both through.
        db.flush()
    except IntegrityError as error:
        if getattr(error.orig, "diag", None) and (
            error.orig.diag.constraint_name == "uq_advisers_email"  # type: ignore[union-attr]
        ):
            raise Conflict("An account with this email already exists.") from None
        raise
    return adviser


# --- Login and sessions ---

SESSION_IDLE_TIMEOUT = timedelta(minutes=30)
SESSION_MAX_LENGTH = timedelta(hours=12)
MAX_FAILED_LOGINS = 10
LOGIN_PAUSE = timedelta(minutes=15)
# Saving last_seen_at on every request would be a write per click. Once a
# minute is plenty for a 30-minute idle timeout.
LAST_SEEN_UPDATE_INTERVAL = timedelta(minutes=1)

LOGIN_FAILED_MESSAGE = "Email or password is incorrect."
LOGIN_PAUSED_MESSAGE = (
    "Too many incorrect attempts. Please wait 15 minutes and try again."
)

TwoFactorStep = Literal["setup_required", "code_required"]


@dataclass(frozen=True)
class LoginSucceeded:
    token: str  # goes in the cookie; never stored
    adviser: Adviser
    two_factor: TwoFactorStep


@dataclass(frozen=True)
class LoginFailed:
    status_code: int
    message: str


@dataclass(frozen=True)
class SessionContext:
    """Who a valid session belongs to. What other modules get from a login."""

    session_id: uuid.UUID
    adviser_id: uuid.UUID
    firm_id: uuid.UUID
    two_factor_completed: bool


def log_in(
    db: Session, *, email: str, password: str, now: datetime
) -> LoginSucceeded | LoginFailed:
    """Check an email and password and, if right, start a session.

    Failures are returned, not raised: raising would roll back the request's
    transaction and lose the failed-attempt count we need to save.
    """
    adviser = db.scalar(select(Adviser).where(Adviser.email == normalise_email(email)))

    if adviser is None:
        # Spend the same time as a real check, so response times don't reveal
        # which emails have accounts.
        check_password(password, _dummy_password_hash())
        return LoginFailed(401, LOGIN_FAILED_MESSAGE)

    if adviser.login_paused_until is not None and adviser.login_paused_until > now:
        return LoginFailed(429, LOGIN_PAUSED_MESSAGE)

    result = check_password(password, adviser.password_hash)
    if not result.valid:
        adviser.failed_login_count += 1
        if adviser.failed_login_count >= MAX_FAILED_LOGINS:
            adviser.login_paused_until = now + LOGIN_PAUSE
            adviser.failed_login_count = 0
        return LoginFailed(401, LOGIN_FAILED_MESSAGE)

    if not adviser.is_active:
        return LoginFailed(401, LOGIN_FAILED_MESSAGE)

    adviser.failed_login_count = 0
    adviser.login_paused_until = None
    adviser.last_login_at = now
    if result.new_hash:
        adviser.password_hash = result.new_hash

    token = secrets.token_urlsafe(32)
    db.add(
        AdviserSession(
            token_hash=_hash_token(token),
            adviser_id=adviser.id,
            firm_id=adviser.firm_id,
            created_at=now,
            last_seen_at=now,
            expires_at=now + SESSION_MAX_LENGTH,
        )
    )
    db.flush()
    two_factor: TwoFactorStep = (
        "code_required" if adviser.totp_enabled else "setup_required"
    )
    return LoginSucceeded(token=token, adviser=adviser, two_factor=two_factor)


def get_session(db: Session, *, token: str, now: datetime) -> SessionContext | None:
    """The session for a cookie token, or None if it isn't valid any more."""
    row = db.execute(
        select(AdviserSession, Adviser.is_active)
        .join(Adviser, Adviser.id == AdviserSession.adviser_id)
        .where(AdviserSession.token_hash == _hash_token(token))
    ).one_or_none()
    if row is None:
        return None
    session, adviser_is_active = row

    if (
        session.ended_at is not None
        or not adviser_is_active
        or now >= session.expires_at
        or now - session.last_seen_at >= SESSION_IDLE_TIMEOUT
    ):
        return None

    if now - session.last_seen_at >= LAST_SEEN_UPDATE_INTERVAL:
        session.last_seen_at = now
        db.flush()

    return SessionContext(
        session_id=session.id,
        adviser_id=session.adviser_id,
        firm_id=session.firm_id,
        two_factor_completed=session.two_factor_completed_at is not None,
    )


def log_out(db: Session, *, token: str, now: datetime) -> None:
    """End the session for this token. Does nothing if there isn't one."""
    session = db.scalar(
        select(AdviserSession).where(AdviserSession.token_hash == _hash_token(token))
    )
    if session is not None and session.ended_at is None:
        session.ended_at = now
        db.flush()


def get_adviser(db: Session, adviser_id: uuid.UUID) -> Adviser:
    adviser = db.get(Adviser, adviser_id)
    assert adviser is not None  # only called with ids from a valid session
    return adviser


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@lru_cache
def _dummy_password_hash() -> str:
    return hash_password(secrets.token_urlsafe(16))
