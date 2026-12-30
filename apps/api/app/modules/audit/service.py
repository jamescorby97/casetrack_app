"""Recording audit events. The only way other modules touch the audit log.

    audit.record(db, AuditAction.LOGIN_SUCCEEDED, now=now)
    audit.record(db, AuditAction.CLIENT_VIEWED, now=now,
                 entity_type="client", entity_id=client.id)

Call it in the same transaction as the action itself: if the action is rolled
back, so is its audit entry, so the log never records things that didn't happen.
The firm and adviser come from the request's RLS context (set at login or by
the session check), so there's no way to pass them in.
"""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import insert
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditEvent

# Values allowed in `details`: IDs, counts, flags, short codes, lists of field
# names. Deliberately no nested objects, to keep personal data out.
DetailValue = str | int | bool | None | list[str]


class AuditAction(StrEnum):
    # Sign-up
    FIRM_CREATED = "firm.created"
    ADVISER_SIGNED_UP = "adviser.signed_up"
    # Login and logout
    LOGIN_SUCCEEDED = "login.succeeded"
    LOGIN_FAILED = "login.failed"
    LOGIN_PAUSED = "login.paused"  # the failure that triggered a pause
    LOGIN_BLOCKED_PAUSED = "login.blocked_paused"  # tried during a pause
    LOGOUT = "logout"
    # Two-factor authentication
    TWO_FACTOR_ENABLED = "two_factor.enabled"
    TWO_FACTOR_PASSED = "two_factor.passed"
    TWO_FACTOR_FAILED = "two_factor.failed"
    TWO_FACTOR_TOO_MANY_FAILURES = "two_factor.too_many_failures"
    RECOVERY_CODE_USED = "recovery_code.used"
    TWO_FACTOR_RESET = "two_factor.reset"
    # Firm
    INVITE_CODE_REGENERATED = "invite_code.regenerated"
    # Clients
    CLIENT_CREATED = "client.created"
    CLIENT_VIEWED = "client.viewed"
    CLIENT_LIST_VIEWED = "client_list.viewed"
    CLIENT_UPDATED = "client.updated"  # details: {"fields": [...]} names only
    # Cases
    CASE_CREATED = "case.created"
    CASE_VIEWED = "case.viewed"
    CASE_LIST_VIEWED = "case_list.viewed"
    CASE_UPDATED = "case.updated"  # details: {"fields": [...]} names only
    CASE_STAGE_CHANGED = "case.stage_changed"  # details: {"from", "to"}
    CASE_NOT_PROCEEDING = "case.not_proceeding"  # details: {"reason"}
    CASE_REOPENED = "case.reopened"
    PIPELINE_VIEWED = "pipeline.viewed"  # details: {"count", "include"}
    NEEDS_ACTION_VIEWED = "needs_action.viewed"  # details: {"count"}
    CASE_NOTE_ADDED = "case.note_added"  # details: {"note_id"}, never the text


def record(
    db: Session,
    action: AuditAction,
    *,
    now: datetime,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    details: dict[str, DetailValue] | None = None,
) -> None:
    # Save pending changes first, so the event is written after the rows it
    # refers to (e.g. a new adviser).
    db.flush()
    # A plain INSERT with no RETURNING: the app role may add audit events but
    # not read them back.
    db.execute(
        insert(AuditEvent).values(
            id=uuid.uuid4(),
            occurred_at=now,
            action=action.value,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details or {},
        )
    )
