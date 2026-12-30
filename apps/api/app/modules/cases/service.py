"""Business rules for cases.

As with clients, every query filters by the adviser explicitly AND runs under
row-level security, so either layer alone keeps advisers apart.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.clock import uk_date
from app.core.errors import Conflict, NotFound
from app.modules.audit.service import AuditAction, record
from app.modules.cases.models import (
    Case,
    CaseNote,
    NotProceedingReason,
    Stage,
    StageEvent,
)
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


@dataclass(frozen=True)
class CaseDetail:
    """Everything the case page shows."""

    case: Case
    stage_history: list[StageEvent]  # oldest first
    notes: list[CaseNote]  # newest first


class PipelineInclude(StrEnum):
    """Cases the pipeline leaves out unless asked for."""

    COMPLETE = "complete"
    NOT_PROCEEDING = "not_proceeding"


@dataclass(frozen=True)
class CaseRow:
    """A case with its client's name, for the lists."""

    case: Case
    client: clients.ClientSummary


@dataclass(frozen=True)
class NeedsAction:
    # Next contact date today or earlier, most overdue first.
    due: list[tuple[CaseRow, int]]  # (row, days overdue: 0 means due today)
    # Active cases with no next contact date, oldest first: nobody is chasing them.
    no_next_contact: list[CaseRow]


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
) -> CaseDetail:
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
    notes = list(
        db.scalars(
            select(CaseNote)
            .where(CaseNote.adviser_id == user.adviser_id, CaseNote.case_id == case.id)
            .order_by(CaseNote.created_at.desc(), CaseNote.id)
        )
    )
    record(db, AuditAction.CASE_VIEWED, now=now, entity_type="case", entity_id=case.id)
    return CaseDetail(case=case, stage_history=history, notes=notes)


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


def add_note(
    db: Session,
    *,
    user: SessionContext,
    case_id: uuid.UUID,
    body: str,
    now: datetime,
) -> CaseNote:
    """Add a note. Allowed on not-proceeding cases too (see CLAUDE.md).
    Notes can't be edited or deleted, so there are no functions for that."""
    case = _get_own_case(db, user, case_id)
    note = CaseNote(
        firm_id=user.firm_id,
        adviser_id=user.adviser_id,
        case_id=case.id,
        body=body,
        created_at=now,
    )
    db.add(note)
    db.flush()
    record(
        db,
        AuditAction.CASE_NOTE_ADDED,
        now=now,
        entity_type="case",
        entity_id=case.id,
        details={"note_id": str(note.id)},
    )
    return note


def list_pipeline(
    db: Session,
    *,
    user: SessionContext,
    include: Collection[PipelineInclude],
    now: datetime,
) -> list[CaseRow]:
    """The adviser's cases. Active only (not complete, not not-proceeding),
    unless `include` asks for those too. Ordered by next contact date, cases
    without one last; the grid can re-sort."""
    query = select(Case).where(Case.adviser_id == user.adviser_id)
    if PipelineInclude.COMPLETE not in include:
        query = query.where(Case.stage != Stage.COMPLETE)
    if PipelineInclude.NOT_PROCEEDING not in include:
        query = query.where(Case.not_proceeding_reason.is_(None))
    cases = list(
        db.scalars(
            query.order_by(
                Case.next_contact_date.asc().nulls_last(), Case.created_at, Case.id
            )
        )
    )
    record(
        db,
        AuditAction.PIPELINE_VIEWED,
        now=now,
        details={"count": len(cases), "include": sorted(include)},
    )
    return _with_clients(db, user, cases)


def needs_action(db: Session, *, user: SessionContext, now: datetime) -> NeedsAction:
    """Active cases due for contact (on or before today, UK date) or with no
    next contact date. Complete and not-proceeding cases never appear."""
    today = uk_date(now)
    cases = list(
        db.scalars(
            select(Case)
            .where(
                Case.adviser_id == user.adviser_id,
                Case.stage != Stage.COMPLETE,
                Case.not_proceeding_reason.is_(None),
                or_(
                    Case.next_contact_date <= today,
                    Case.next_contact_date.is_(None),
                ),
            )
            .order_by(
                Case.next_contact_date.asc().nulls_last(), Case.created_at, Case.id
            )
        )
    )
    record(db, AuditAction.NEEDS_ACTION_VIEWED, now=now, details={"count": len(cases)})
    rows = _with_clients(db, user, cases)
    return NeedsAction(
        due=[
            (row, (today - row.case.next_contact_date).days)
            for row in rows
            if row.case.next_contact_date is not None
        ],
        no_next_contact=[row for row in rows if row.case.next_contact_date is None],
    )


def _with_clients(
    db: Session, user: SessionContext, cases: list[Case]
) -> list[CaseRow]:
    names = clients.summaries(db, user=user, client_ids={c.client_id for c in cases})
    # Every case's client is the adviser's own (the database guarantees it), so
    # a missing name would be a bug: fail loudly rather than show a blank.
    return [CaseRow(case=c, client=names[c.client_id]) for c in cases]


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
