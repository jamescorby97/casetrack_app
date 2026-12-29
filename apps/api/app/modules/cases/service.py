"""Business rules for cases.

As with clients, every query filters by the adviser explicitly AND runs under
row-level security, so either layer alone keeps advisers apart.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.modules.audit.service import AuditAction, record
from app.modules.cases.models import Case, NotProceedingReason, Stage, StageEvent
from app.modules.clients import service as clients
from app.modules.identity.service import SessionContext

NOT_FOUND_MESSAGE = "Case not found."
READ_ONLY_MESSAGE = "This case is marked not proceeding. Reopen it to make changes."
ACTUAL_FEE_MESSAGE = (
    "The actual proc fee can only be entered once the case is complete."
)
LEAVING_COMPLETE_MESSAGE = (
    "Remove the actual proc fee before moving this case out of complete."
)


def create_case(
    db: Session,
    *,
    user: SessionContext,
    client_id: uuid.UUID,
    columns: dict[str, Any],
    now: datetime,
) -> Case:
    clients.require_own_client(db, user=user, client_id=client_id)
    case = Case(
        firm_id=user.firm_id,
        adviser_id=user.adviser_id,
        client_id=client_id,
        stage=Stage.NEW_LEAD,
        created_at=now,
        updated_at=now,
        **columns,
    )
    db.add(case)
    db.flush()
    _add_stage_event(db, user, case, from_stage=None, to_stage=Stage.NEW_LEAD, now=now)
    record(db, AuditAction.CASE_CREATED, now=now, entity_type="case", entity_id=case.id)
    return case


def list_client_cases(
    db: Session, *, user: SessionContext, client_id: uuid.UUID, now: datetime
) -> list[Case]:
    """A client's cases, newest first."""
    clients.require_own_client(db, user=user, client_id=client_id)
    cases = list(
        db.scalars(
            select(Case)
            .where(Case.adviser_id == user.adviser_id, Case.client_id == client_id)
            .order_by(Case.created_at.desc(), Case.id)
        )
    )
    record(
        db,
        AuditAction.CASE_LIST_VIEWED,
        now=now,
        entity_type="client",
        entity_id=client_id,
        details={"count": len(cases)},
    )
    return cases


def view_case(
    db: Session, *, user: SessionContext, case_id: uuid.UUID, now: datetime
) -> tuple[Case, list[StageEvent]]:
    case = _get_own_case(db, user, case_id)
    history = list(
        db.scalars(
            select(StageEvent)
            .where(
                StageEvent.adviser_id == user.adviser_id,
                StageEvent.case_id == case.id,
            )
            .order_by(StageEvent.changed_at, StageEvent.id)
        )
    )
    record(db, AuditAction.CASE_VIEWED, now=now, entity_type="case", entity_id=case.id)
    return case, history


def update_case(
    db: Session,
    *,
    user: SessionContext,
    case_id: uuid.UUID,
    changes: dict[str, Any],
    now: datetime,
) -> Case:
    case = _get_own_case(db, user, case_id)
    _require_active(case)
    changed_fields = sorted(
        column for column, value in changes.items() if getattr(case, column) != value
    )
    if not changed_fields:
        return case
    if (
        "actual_proc_fee_pence" in changed_fields
        and changes["actual_proc_fee_pence"] is not None
        and case.stage != Stage.COMPLETE
    ):
        raise Conflict(ACTUAL_FEE_MESSAGE)
    for column in changed_fields:
        setattr(case, column, changes[column])
    case.updated_at = now
    db.flush()
    record(
        db,
        AuditAction.CASE_UPDATED,
        now=now,
        entity_type="case",
        entity_id=case.id,
        details={"fields": changed_fields},
    )
    return case


def change_stage(
    db: Session,
    *,
    user: SessionContext,
    case_id: uuid.UUID,
    stage: Stage,
    now: datetime,
) -> Case:
    """Move a case to any stage: forwards, backwards or skipping (see CLAUDE.md)."""
    case = _get_own_case(db, user, case_id)
    _require_active(case)
    if case.stage == stage:
        return case
    if case.actual_proc_fee_pence is not None:
        # Only complete cases can have an actual fee; don't silently drop it.
        raise Conflict(LEAVING_COMPLETE_MESSAGE)
    from_stage = Stage(case.stage)
    case.stage = stage
    case.updated_at = now
    db.flush()
    _add_stage_event(db, user, case, from_stage=from_stage, to_stage=stage, now=now)
    record(
        db,
        AuditAction.CASE_STAGE_CHANGED,
        now=now,
        entity_type="case",
        entity_id=case.id,
        details={"from": from_stage.value, "to": stage.value},
    )
    return case


def mark_not_proceeding(
    db: Session,
    *,
    user: SessionContext,
    case_id: uuid.UUID,
    reason: NotProceedingReason,
    now: datetime,
) -> Case:
    case = _get_own_case(db, user, case_id)
    _require_active(case)
    case.not_proceeding_reason = reason
    case.not_proceeding_at = now
    case.updated_at = now
    db.flush()
    record(
        db,
        AuditAction.CASE_NOT_PROCEEDING,
        now=now,
        entity_type="case",
        entity_id=case.id,
        details={"reason": reason.value},
    )
    return case


def reopen_case(
    db: Session, *, user: SessionContext, case_id: uuid.UUID, now: datetime
) -> Case:
    """Make a not-proceeding case active again, at the stage it stopped at."""
    case = _get_own_case(db, user, case_id)
    if case.not_proceeding_reason is None:
        raise Conflict("This case is already active.")
    case.not_proceeding_reason = None
    case.not_proceeding_at = None
    case.updated_at = now
    db.flush()
    record(
        db, AuditAction.CASE_REOPENED, now=now, entity_type="case", entity_id=case.id
    )
    return case


def _get_own_case(db: Session, user: SessionContext, case_id: uuid.UUID) -> Case:
    case = db.scalar(
        select(Case).where(Case.id == case_id, Case.adviser_id == user.adviser_id)
    )
    if case is None:
        raise NotFound(NOT_FOUND_MESSAGE)
    return case


def _require_active(case: Case) -> None:
    if case.not_proceeding_reason is not None:
        raise Conflict(READ_ONLY_MESSAGE)


def _add_stage_event(
    db: Session,
    user: SessionContext,
    case: Case,
    *,
    from_stage: Stage | None,
    to_stage: Stage,
    now: datetime,
) -> None:
    db.add(
        StageEvent(
            firm_id=user.firm_id,
            adviser_id=user.adviser_id,
            case_id=case.id,
            from_stage=from_stage,
            to_stage=to_stage,
            changed_at=now,
        )
    )
    db.flush()
