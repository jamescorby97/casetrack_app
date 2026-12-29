"""The audit log itself: who it's recorded for, and what the app may NOT do."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.core.firm_context import clear_context
from app.modules.audit.service import AuditAction, record
from tests.audit_helpers import audit_events
from tests.factories import act_as, make_adviser, make_firm

NOW = datetime(2027, 1, 4, 9, 0, tzinfo=UTC)


def test_event_is_recorded_for_the_current_adviser_and_firm(db: Session) -> None:
    adviser = make_adviser(db, make_firm(db))  # now acting as this adviser
    entity_id = uuid.uuid4()

    record(
        db,
        AuditAction.INVITE_CODE_REGENERATED,
        now=NOW,
        entity_type="firm",
        entity_id=entity_id,
        details={"count": 1, "fields": ["a", "b"]},
    )

    [event] = audit_events(db)
    assert event.action == "invite_code.regenerated"
    assert event.adviser_id == adviser.id
    assert event.firm_id == adviser.firm_id
    assert event.entity_type == "firm"
    assert event.entity_id == entity_id
    assert event.details == {"count": 1, "fields": ["a", "b"]}


def test_cannot_record_when_acting_for_nobody(db: Session) -> None:
    make_adviser(db, make_firm(db))
    clear_context(db)

    # Refused by row-level security: there's no one to record it for.
    with pytest.raises(ProgrammingError, match="row-level security"):
        record(db, AuditAction.LOGOUT, now=NOW)


def test_cannot_record_an_event_as_someone_else(db: Session) -> None:
    other = make_adviser(db, make_firm(db))
    me = make_adviser(db, make_firm(db))
    act_as(db, me)

    with pytest.raises(ProgrammingError, match="row-level security"):
        db.execute(
            text(
                "INSERT INTO audit_events (id, occurred_at, firm_id, adviser_id, "
                "action) VALUES (gen_random_uuid(), now(), :firm, :adviser, 'x')"
            ),
            {"firm": other.firm_id, "adviser": other.id},
        )


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM audit_events",
        "UPDATE audit_events SET action = 'tampered'",
        "DELETE FROM audit_events",
        "TRUNCATE audit_events",
    ],
)
def test_app_cannot_read_change_or_delete_the_log(db: Session, statement: str) -> None:
    make_adviser(db, make_firm(db))
    record(db, AuditAction.LOGOUT, now=NOW)

    with pytest.raises(ProgrammingError, match="permission denied"):
        db.execute(text(statement))
