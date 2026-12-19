"""Database tables for the identity module: firms and the advisers in them."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Firm(Base):
    """An umbrella company. Its advisers are mostly sole traders under it."""

    __tablename__ = "firms"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Free text and not unique: we never identify or match firms by name.
    name: Mapped[str] = mapped_column(String(200))
    # Random code new advisers sign up with to join this firm.
    invite_code: Mapped[str] = mapped_column(String(32), unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Adviser(Base):
    """A person who logs in. Belongs to exactly one firm."""

    __tablename__ = "advisers"
    __table_args__ = (
        # Emails are compared case-insensitively, so we always store them in
        # lowercase. The service lowercases them; this is the safety net.
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    firm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("firms.id", ondelete="RESTRICT"), index=True
    )
    # Unique across the whole platform: one email is one account in one firm.
    email: Mapped[str] = mapped_column(String(320), unique=True)
    full_name: Mapped[str] = mapped_column(String(200))
    # Argon2id hash. The password itself is never stored.
    password_hash: Mapped[str] = mapped_column(String(255))

    # Two-factor authentication with an authenticator app (TOTP). The secret
    # is set when the adviser starts setting up 2FA and enabled once they
    # confirm a code. Stored ENCRYPTED (app.core.encryption), never in plain text.
    totp_secret: Mapped[str | None] = mapped_column(String(255))
    # Time step of the last accepted code, so the same code can't be used twice.
    totp_last_used_step: Mapped[int | None] = mapped_column(BigInteger)
    totp_enabled: Mapped[bool] = mapped_column(
        default=False, server_default=text("false")
    )

    # Lets us switch an account off without deleting it.
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Wrong passwords in a row. Reset on a successful login or when a pause starts.
    failed_login_count: Mapped[int] = mapped_column(default=0, server_default=text("0"))
    # Set after too many wrong passwords: no logins accepted until this time.
    login_paused_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Lets code use `adviser.firm`. Python-side only: no database change.
    firm: Mapped[Firm] = relationship()


class AdviserSession(Base):
    """A logged-in browser. The cookie holds a random token; we store its hash."""

    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # SHA-256 of the cookie token (64 hex characters). A copy of the database
    # can't be used to log in, because the tokens themselves aren't in it.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    adviser_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("advisers.id", ondelete="CASCADE"), index=True
    )
    firm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("firms.id", ondelete="RESTRICT"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Updated as the adviser uses the app; 30 minutes without use ends it.
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Hard limit: 12 hours after login, however active.
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Set once the 2FA code is accepted. Until then the session can only be
    # used to finish 2FA, not to see any data.
    two_factor_completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    # Wrong 2FA or recovery codes in this session; 5 ends the session.
    failed_two_factor_count: Mapped[int] = mapped_column(
        default=0, server_default=text("0")
    )
    # Set on logout, or after too many wrong 2FA codes.
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    adviser: Mapped[Adviser] = relationship()


class RecoveryCode(Base):
    """A one-time code to log in without the authenticator app (lost phone)."""

    __tablename__ = "recovery_codes"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    adviser_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("advisers.id", ondelete="CASCADE"), index=True
    )
    firm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("firms.id", ondelete="RESTRICT"), index=True
    )
    # SHA-256 of the code. Codes are long and random (16 characters, about 80
    # bits), so a fast hash is safe, and we can look a code up by its hash.
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Set when used; each code works once.
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
