"""Business rules for firms and advisers.

Other modules must use the functions here, never the identity models directly.

Row-level security: every query here runs as a specific adviser in a specific
firm (app.core.firm_context). The few lookups that must happen BEFORE we know
who that is (sign-up by invite code, login by email, the session check by
token) go through the database's "front door" functions, which return only
IDs; we then set the context and carry on under RLS.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Literal

from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import encryption, totp
from app.core.errors import BadRequest, Conflict, InvalidInput
from app.core.firm_context import set_context
from app.core.passwords import password_problem
from app.core.security import check_password, hash_password
from app.modules.audit.service import AuditAction, record
from app.modules.identity.models import Adviser, AdviserSession, Firm, RecoveryCode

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


def get_invite_code(db: Session, *, firm_id: uuid.UUID) -> str:
    """The code new advisers use to join this firm."""
    return _firm(db, firm_id).invite_code


def regenerate_invite_code(db: Session, *, firm_id: uuid.UUID, now: datetime) -> str:
    """Replace the firm's invite code. The old one stops working at once."""
    firm = _firm(db, firm_id)
    firm.invite_code = generate_invite_code()
    record(
        db,
        AuditAction.INVITE_CODE_REGENERATED,
        now=now,
        entity_type="firm",
        entity_id=firm.id,
    )
    return firm.invite_code


def _firm(db: Session, firm_id: uuid.UUID) -> Firm:
    firm = db.get(Firm, firm_id)
    assert firm is not None  # only called with the firm from a valid session
    return firm


def sign_up_new_firm(
    db: Session,
    *,
    firm_name: str | None,
    email: str,
    full_name: str,
    password: str,
    now: datetime,
) -> Adviser:
    """Create a firm and its first adviser.

    The web app doesn't ask for a firm name (each adviser signs up as
    themselves; firms join advisers up later, by invite), so the firm is
    named after the adviser unless a name is given.
    """
    _check_password(password)
    # Choose the IDs first, so we can act as the new adviser in the new firm
    # before inserting: RLS only lets us create rows for "ourselves".
    firm_id, adviser_id = uuid.uuid4(), uuid.uuid4()
    set_context(db, firm_id=firm_id, adviser_id=adviser_id)
    name = (firm_name or full_name).strip()
    firm = Firm(id=firm_id, name=name, invite_code=generate_invite_code())
    db.add(firm)
    db.flush()
    # If the email is taken this raises, and the whole request (firm included)
    # is rolled back by the per-request transaction.
    adviser = _create_adviser(
        db,
        adviser_id=adviser_id,
        firm=firm,
        email=email,
        full_name=full_name,
        password=password,
    )
    record(db, AuditAction.FIRM_CREATED, now=now, entity_type="firm", entity_id=firm_id)
    record(
        db,
        AuditAction.ADVISER_SIGNED_UP,
        now=now,
        entity_type="adviser",
        entity_id=adviser_id,
        details={"joined_with": "new_firm"},
    )
    return adviser


def sign_up_with_invite(
    db: Session,
    *,
    invite_code: str,
    email: str,
    full_name: str,
    password: str,
    now: datetime,
) -> Adviser:
    """Create an adviser in the firm that owns this invite code."""
    _check_password(password)
    # Front door: we don't know the firm yet, so RLS would hide it.
    firm_id = db.scalar(
        text("SELECT auth_find_firm_by_invite_code(:code)"),
        {"code": normalise_invite_code(invite_code)},
    )
    if firm_id is None:
        raise BadRequest("Invite code not recognised.")
    adviser_id = uuid.uuid4()
    set_context(db, firm_id=firm_id, adviser_id=adviser_id)
    adviser = _create_adviser(
        db,
        adviser_id=adviser_id,
        firm=_firm(db, firm_id),
        email=email,
        full_name=full_name,
        password=password,
    )
    record(
        db,
        AuditAction.ADVISER_SIGNED_UP,
        now=now,
        entity_type="adviser",
        entity_id=adviser_id,
        details={"joined_with": "invite_code"},
    )
    return adviser


def _check_password(password: str) -> None:
    if problem := password_problem(password):
        raise InvalidInput(problem)


def _create_adviser(
    db: Session,
    *,
    adviser_id: uuid.UUID,
    firm: Firm,
    email: str,
    full_name: str,
    password: str,
) -> Adviser:
    adviser = Adviser(
        id=adviser_id,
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


# Stands in for a session when a script acts as an adviser (see act_as_adviser).
NO_SESSION = uuid.UUID(int=0)


def act_as_adviser(db: Session, *, email: str) -> SessionContext | None:
    """For scripts run by us on the server, never for routes: act as the
    adviser with this login email, as if they'd logged in, so other modules'
    functions run as them under row-level security. None if there's no such
    adviser. There's no login session, so session_id is NO_SESSION.
    """
    adviser = _find_adviser_by_email(db, email)
    if adviser is None:
        return None
    return SessionContext(
        session_id=NO_SESSION,
        adviser_id=adviser.id,
        firm_id=adviser.firm_id,
        two_factor_completed=False,
    )


def log_in(
    db: Session, *, email: str, password: str, now: datetime
) -> LoginSucceeded | LoginFailed:
    """Check an email and password and, if right, start a session.

    Failures are returned, not raised: raising would roll back the request's
    transaction and lose the failed-attempt count we need to save.
    """
    adviser = _find_adviser_by_email(db, email)

    if adviser is None:
        # Spend the same time as a real check, so response times don't reveal
        # which emails have accounts.
        check_password(password, _dummy_password_hash())
        return LoginFailed(401, LOGIN_FAILED_MESSAGE)

    if adviser.login_paused_until is not None and adviser.login_paused_until > now:
        record(db, AuditAction.LOGIN_BLOCKED_PAUSED, now=now)
        return LoginFailed(429, LOGIN_PAUSED_MESSAGE)

    result = check_password(password, adviser.password_hash)
    if not result.valid:
        adviser.failed_login_count += 1
        record(
            db,
            AuditAction.LOGIN_FAILED,
            now=now,
            details={"reason": "wrong_password"},
        )
        if adviser.failed_login_count >= MAX_FAILED_LOGINS:
            adviser.login_paused_until = now + LOGIN_PAUSE
            adviser.failed_login_count = 0
            record(db, AuditAction.LOGIN_PAUSED, now=now)
        return LoginFailed(401, LOGIN_FAILED_MESSAGE)

    if not adviser.is_active:
        record(db, AuditAction.LOGIN_FAILED, now=now, details={"reason": "deactivated"})
        return LoginFailed(401, LOGIN_FAILED_MESSAGE)

    adviser.failed_login_count = 0
    adviser.login_paused_until = None
    adviser.last_login_at = now
    if result.new_hash:
        adviser.password_hash = result.new_hash

    token = secrets.token_urlsafe(32)
    session = AdviserSession(
        token_hash=_hash_token(token),
        adviser_id=adviser.id,
        firm_id=adviser.firm_id,
        created_at=now,
        last_seen_at=now,
        expires_at=now + SESSION_MAX_LENGTH,
    )
    db.add(session)
    db.flush()
    # Password accepted; the login is only complete after 2FA (two_factor.passed).
    record(
        db,
        AuditAction.LOGIN_SUCCEEDED,
        now=now,
        entity_type="session",
        entity_id=session.id,
    )
    two_factor: TwoFactorStep = (
        "code_required" if adviser.totp_enabled else "setup_required"
    )
    return LoginSucceeded(token=token, adviser=adviser, two_factor=two_factor)


def get_session(db: Session, *, token: str, now: datetime) -> SessionContext | None:
    """The session for a cookie token, or None if it isn't valid any more.

    Also sets the request's firm context to that adviser, so everything after
    this in the request runs under row-level security as them.
    """
    if not _act_as_session_owner(db, token):
        return None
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
    if not _act_as_session_owner(db, token):
        return
    session = db.scalar(
        select(AdviserSession).where(AdviserSession.token_hash == _hash_token(token))
    )
    if session is not None and session.ended_at is None:
        session.ended_at = now
        record(
            db, AuditAction.LOGOUT, now=now, entity_type="session", entity_id=session.id
        )


def get_adviser(db: Session, adviser_id: uuid.UUID) -> Adviser:
    adviser = db.get(Adviser, adviser_id)
    assert adviser is not None  # only called with ids from a valid session
    return adviser


def _find_adviser_by_email(db: Session, email: str) -> Adviser | None:
    """Front door: find an adviser by email in any firm, then act as them."""
    row = db.execute(
        text("SELECT adviser_id, firm_id FROM auth_find_adviser_by_email(:email)"),
        {"email": normalise_email(email)},
    ).one_or_none()
    if row is None:
        return None
    set_context(db, firm_id=row.firm_id, adviser_id=row.adviser_id)
    return db.get(Adviser, row.adviser_id)


def _act_as_session_owner(db: Session, token: str) -> bool:
    """Front door: act as whoever owns this token's session, if anyone."""
    row = db.execute(
        text("SELECT adviser_id, firm_id FROM auth_find_session(:token_hash)"),
        {"token_hash": _hash_token(token)},
    ).one_or_none()
    if row is None:
        return False
    set_context(db, firm_id=row.firm_id, adviser_id=row.adviser_id)
    return True


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@lru_cache
def _dummy_password_hash() -> str:
    return hash_password(secrets.token_urlsafe(16))


# --- Two-factor authentication ---

MAX_FAILED_TWO_FACTOR = 5
RECOVERY_CODE_COUNT = 10
RECOVERY_CODE_LENGTH = 16

WRONG_CODE_MESSAGE = "That code isn't right. Please try again."
TOO_MANY_CODES_MESSAGE = "Too many incorrect codes. Please log in again."


@dataclass(frozen=True)
class TwoFactorSetup:
    setup_uri: str  # the frontend shows this as a QR code
    secret: str  # for typing into the app by hand if scanning doesn't work


@dataclass(frozen=True)
class TwoFactorPassed:
    new_token: str  # the session's new cookie token
    recovery_codes: list[str] | None = None  # only when 2FA is first confirmed
    remaining_recovery_codes: int | None = None  # only after using one


@dataclass(frozen=True)
class TwoFactorFailed:
    message: str
    session_ended: bool


def start_two_factor_setup(db: Session, *, session_id: uuid.UUID) -> TwoFactorSetup:
    """Give the adviser a new secret to add to their authenticator app.

    Calling it again replaces the secret, until 2FA has been confirmed.
    """
    adviser = _session(db, session_id).adviser
    if adviser.totp_enabled:
        raise Conflict("Two-factor authentication is already set up.")
    secret = totp.generate_secret()
    adviser.totp_secret = encryption.encrypt(secret)
    adviser.totp_last_used_step = None
    db.flush()
    return TwoFactorSetup(
        setup_uri=totp.setup_uri(secret, adviser.email), secret=secret
    )


def confirm_two_factor_setup(
    db: Session, *, session_id: uuid.UUID, code: str, now: datetime
) -> TwoFactorPassed | TwoFactorFailed:
    """Check the first code from the app; if right, switch 2FA on."""
    session = _session(db, session_id)
    adviser = session.adviser
    if adviser.totp_enabled:
        raise Conflict("Two-factor authentication is already set up.")
    if adviser.totp_secret is None:
        raise BadRequest("Start two-factor setup first.")

    if not _code_is_valid(adviser, code, now):
        return _record_failed_code(db, session, now)

    adviser.totp_enabled = True
    recovery_codes = _replace_recovery_codes(db, adviser, now)
    new_token = _complete_two_factor(db, session, now)
    record(
        db,
        AuditAction.TWO_FACTOR_ENABLED,
        now=now,
        entity_type="session",
        entity_id=session.id,
    )
    return TwoFactorPassed(new_token=new_token, recovery_codes=recovery_codes)


def verify_two_factor(
    db: Session, *, session_id: uuid.UUID, code: str, now: datetime
) -> TwoFactorPassed | TwoFactorFailed:
    """Check the code from the app at login."""
    session = _session(db, session_id)
    if not session.adviser.totp_enabled:
        raise BadRequest("Set up two-factor authentication first.")
    if not _code_is_valid(session.adviser, code, now):
        return _record_failed_code(db, session, now)
    new_token = _complete_two_factor(db, session, now)
    record(
        db,
        AuditAction.TWO_FACTOR_PASSED,
        now=now,
        entity_type="session",
        entity_id=session.id,
    )
    return TwoFactorPassed(new_token=new_token)


def use_recovery_code(
    db: Session, *, session_id: uuid.UUID, code: str, now: datetime
) -> TwoFactorPassed | TwoFactorFailed:
    """Log in with a one-time recovery code instead of the app."""
    session = _session(db, session_id)
    if not session.adviser.totp_enabled:
        raise BadRequest("Set up two-factor authentication first.")
    recovery_code = db.scalar(
        select(RecoveryCode).where(
            RecoveryCode.adviser_id == session.adviser_id,
            RecoveryCode.code_hash == _hash_token(normalise_recovery_code(code)),
            RecoveryCode.used_at.is_(None),
        )
    )
    if recovery_code is None:
        return _record_failed_code(db, session, now)

    recovery_code.used_at = now
    new_token = _complete_two_factor(db, session, now)
    remaining = len(
        db.scalars(
            select(RecoveryCode.id).where(
                RecoveryCode.adviser_id == session.adviser_id,
                RecoveryCode.used_at.is_(None),
            )
        ).all()
    )
    record(
        db,
        AuditAction.RECOVERY_CODE_USED,
        now=now,
        entity_type="session",
        entity_id=session.id,
        details={"remaining_recovery_codes": remaining},
    )
    return TwoFactorPassed(new_token=new_token, remaining_recovery_codes=remaining)


def reset_two_factor(db: Session, *, email: str, now: datetime) -> Adviser | None:
    """Admin action for a lost phone (after checking who they are).

    Clears 2FA and recovery codes and logs out every session; the adviser sets
    2FA up again at their next login. Returns None if no adviser has that email.
    """
    adviser = _find_adviser_by_email(db, email)
    if adviser is None:
        return None
    adviser.totp_secret = None
    adviser.totp_enabled = False
    adviser.totp_last_used_step = None
    db.execute(delete(RecoveryCode).where(RecoveryCode.adviser_id == adviser.id))
    for session in db.scalars(
        select(AdviserSession).where(
            AdviserSession.adviser_id == adviser.id, AdviserSession.ended_at.is_(None)
        )
    ):
        session.ended_at = now
    record(
        db,
        AuditAction.TWO_FACTOR_RESET,
        now=now,
        entity_type="adviser",
        entity_id=adviser.id,
        details={"by": "admin_script"},
    )
    return adviser


def generate_recovery_code() -> str:
    """16 easy-to-read characters, shown in groups of 4: ABCD-EFGH-JKMN-PQRS."""
    raw = "".join(
        secrets.choice(INVITE_CODE_ALPHABET) for _ in range(RECOVERY_CODE_LENGTH)
    )
    return "-".join(raw[i : i + 4] for i in range(0, RECOVERY_CODE_LENGTH, 4))


def normalise_recovery_code(code: str) -> str:
    """Ignore case, spaces and dashes, as for invite codes."""
    return code.replace(" ", "").replace("-", "").upper()


def _session(db: Session, session_id: uuid.UUID) -> AdviserSession:
    session = db.get(AdviserSession, session_id)
    assert session is not None  # only called with ids from a valid session
    return session


def _code_is_valid(adviser: Adviser, code: str, now: datetime) -> bool:
    assert adviser.totp_secret is not None
    step = totp.match_code(
        encryption.decrypt(adviser.totp_secret),
        code,
        now,
        last_used_step=adviser.totp_last_used_step,
    )
    if step is None:
        return False
    adviser.totp_last_used_step = step
    return True


def _record_failed_code(
    db: Session, session: AdviserSession, now: datetime
) -> TwoFactorFailed:
    session.failed_two_factor_count += 1
    record(
        db,
        AuditAction.TWO_FACTOR_FAILED,
        now=now,
        entity_type="session",
        entity_id=session.id,
    )
    if session.failed_two_factor_count >= MAX_FAILED_TWO_FACTOR:
        session.ended_at = now
        record(
            db,
            AuditAction.TWO_FACTOR_TOO_MANY_FAILURES,
            now=now,
            entity_type="session",
            entity_id=session.id,
        )
        return TwoFactorFailed(TOO_MANY_CODES_MESSAGE, session_ended=True)
    return TwoFactorFailed(WRONG_CODE_MESSAGE, session_ended=False)


def _complete_two_factor(db: Session, session: AdviserSession, now: datetime) -> str:
    """Mark the session fully logged in and give it a new token."""
    new_token = secrets.token_urlsafe(32)
    session.token_hash = _hash_token(new_token)
    session.two_factor_completed_at = now
    session.failed_two_factor_count = 0
    db.flush()
    return new_token


def _replace_recovery_codes(db: Session, adviser: Adviser, now: datetime) -> list[str]:
    db.execute(delete(RecoveryCode).where(RecoveryCode.adviser_id == adviser.id))
    codes = [generate_recovery_code() for _ in range(RECOVERY_CODE_COUNT)]
    db.add_all(
        RecoveryCode(
            adviser_id=adviser.id,
            firm_id=adviser.firm_id,
            code_hash=_hash_token(normalise_recovery_code(code)),
            created_at=now,
        )
        for code in codes
    )
    db.flush()
    return codes
