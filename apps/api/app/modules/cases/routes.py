"""HTTP endpoints for cases. Thin: parse, call the service, return."""

import uuid

from fastapi import APIRouter, status

from app.core.clock import Now
from app.core.database import DbSession
from app.modules.cases import service
from app.modules.cases.schemas import (
    CaseCreate,
    CaseDetailResponse,
    CaseListResponse,
    CaseResponse,
    CaseUpdate,
    NoteCreate,
    NoteResponse,
    NotProceedingRequest,
    StageChangeRequest,
    StageEventResponse,
)
from app.modules.identity.dependencies import CurrentAdviser

router = APIRouter(tags=["cases"])


@router.post("/clients/{client_id}/cases", status_code=status.HTTP_201_CREATED)
def create_case(
    client_id: uuid.UUID,
    body: CaseCreate,
    user: CurrentAdviser,
    db: DbSession,
    now: Now,
) -> CaseResponse:
    case = service.create_case(
        db, user=user, client_id=client_id, columns=body.to_columns(), now=now
    )
    return CaseResponse.from_case(case)


@router.get("/clients/{client_id}/cases")
def list_client_cases(
    client_id: uuid.UUID, user: CurrentAdviser, db: DbSession, now: Now
) -> CaseListResponse:
    cases = service.list_client_cases(db, user=user, client_id=client_id, now=now)
    return CaseListResponse(cases=[CaseResponse.from_case(c) for c in cases])


@router.get("/cases/{case_id}")
def get_case(
    case_id: uuid.UUID, user: CurrentAdviser, db: DbSession, now: Now
) -> CaseDetailResponse:
    detail = service.view_case(db, user=user, case_id=case_id, now=now)
    return CaseDetailResponse(
        **CaseResponse.from_case(detail.case).model_dump(),
        stage_history=[StageEventResponse.from_event(e) for e in detail.stage_history],
        notes=[NoteResponse.from_note(n) for n in detail.notes],
    )


@router.patch("/cases/{case_id}")
def update_case(
    case_id: uuid.UUID,
    body: CaseUpdate,
    user: CurrentAdviser,
    db: DbSession,
    now: Now,
) -> CaseResponse:
    case = service.update_case(
        db, user=user, case_id=case_id, changes=body.to_column_changes(), now=now
    )
    return CaseResponse.from_case(case)


@router.post("/cases/{case_id}/stage")
def change_stage(
    case_id: uuid.UUID,
    body: StageChangeRequest,
    user: CurrentAdviser,
    db: DbSession,
    now: Now,
) -> CaseResponse:
    case = service.change_stage(
        db, user=user, case_id=case_id, stage=body.stage, now=now
    )
    return CaseResponse.from_case(case)


@router.post("/cases/{case_id}/not-proceeding")
def mark_not_proceeding(
    case_id: uuid.UUID,
    body: NotProceedingRequest,
    user: CurrentAdviser,
    db: DbSession,
    now: Now,
) -> CaseResponse:
    case = service.mark_not_proceeding(
        db, user=user, case_id=case_id, reason=body.reason, now=now
    )
    return CaseResponse.from_case(case)


@router.post("/cases/{case_id}/reopen")
def reopen_case(
    case_id: uuid.UUID, user: CurrentAdviser, db: DbSession, now: Now
) -> CaseResponse:
    case = service.reopen_case(db, user=user, case_id=case_id, now=now)
    return CaseResponse.from_case(case)


@router.post("/cases/{case_id}/notes", status_code=status.HTTP_201_CREATED)
def add_note(
    case_id: uuid.UUID,
    body: NoteCreate,
    user: CurrentAdviser,
    db: DbSession,
    now: Now,
) -> NoteResponse:
    note = service.add_note(db, user=user, case_id=case_id, body=body.body, now=now)
    return NoteResponse.from_note(note)
