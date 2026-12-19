"""Database tables for the identity module: firms and the advisers in them."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func, text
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
    # is set when the adviser starts setting up 2FA; enabled once confirmed.
    totp_secret: Mapped[str | None] = mapped_column(String(64))
    totp_enabled: Mapped[bool] = mapped_column(
        default=False, server_default=text("false")
    )

    # Lets us switch an account off without deleting it.
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Lets code use `adviser.firm`. Python-side only: no database change.
    firm: Mapped[Firm] = relationship()
