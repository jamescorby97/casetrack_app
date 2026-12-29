"""The audit log: a permanent, append-only record of who did what, and when."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AuditEvent(Base):
    __tablename__ = "audit_events"
    __table_args__ = (
        # "What did this firm/adviser do, and when?"
        Index("ix_audit_events_firm_id_occurred_at", "firm_id", "occurred_at"),
        # "Who touched this record?"
        Index("ix_audit_events_entity", "entity_type", "entity_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # Filled in by the DATABASE from the request's RLS context, so code can't
    # record an event as someone else. RESTRICT: an adviser or firm with
    # history can't be deleted (deactivate instead).
    firm_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("firms.id", ondelete="RESTRICT"),
        server_default=text("app_current_firm_id()"),
    )
    adviser_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("advisers.id", ondelete="RESTRICT"),
        index=True,
        server_default=text("app_current_adviser_id()"),
    )

    # A fixed name from AuditAction, e.g. "login.succeeded".
    action: Mapped[str] = mapped_column(String(64))
    # What it was done to, e.g. ("client", <id>). Empty for logins and the like.
    entity_type: Mapped[str | None] = mapped_column(String(32))
    entity_id: Mapped[uuid.UUID | None]
    # IDs and flags only. Never names, contact details, figures or old/new values.
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, server_default=text("'{}'::jsonb")
    )
