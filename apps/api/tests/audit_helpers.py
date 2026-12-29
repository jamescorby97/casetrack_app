"""Reading the audit log in tests. The app role can't read it, so this reads
it as the owner (as James would)."""

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditEvent
from tests.factories import as_owner


@dataclass(frozen=True)
class Event:
    action: str
    adviser_id: uuid.UUID
    firm_id: uuid.UUID
    entity_type: str | None
    entity_id: uuid.UUID | None
    details: dict[str, Any]


def audit_events(db: Session, adviser_id: uuid.UUID | None = None) -> list[Event]:
    """Every audit event (or one adviser's), as the owner sees them."""
    query = select(AuditEvent)
    if adviser_id is not None:
        query = query.where(AuditEvent.adviser_id == adviser_id)
    with as_owner(db):
        return [
            Event(
                action=e.action,
                adviser_id=e.adviser_id,
                firm_id=e.firm_id,
                entity_type=e.entity_type,
                entity_id=e.entity_id,
                details=e.details,
            )
            for e in db.scalars(query)
        ]


def actions(db: Session, adviser_id: uuid.UUID | None = None) -> list[str]:
    """The actions recorded, sorted (events in one request share a timestamp)."""
    return sorted(e.action for e in audit_events(db, adviser_id))
