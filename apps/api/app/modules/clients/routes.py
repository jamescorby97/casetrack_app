"""HTTP endpoints for clients. Thin: parse, call the service, return."""

import uuid

from fastapi import APIRouter, status

from app.core.clock import Now
from app.core.database import DbSession
from app.modules.clients import service
from app.modules.clients.schemas import (
    ClientCreate,
    ClientListResponse,
    ClientResponse,
    ClientUpdate,
)
from app.modules.identity.dependencies import CurrentAdviser

router = APIRouter(prefix="/clients", tags=["clients"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_client(
    body: ClientCreate, user: CurrentAdviser, db: DbSession, now: Now
) -> ClientResponse:
    client = service.create_client(db, user=user, columns=body.to_columns(), now=now)
    return ClientResponse.from_client(client)


@router.get("")
def list_clients(user: CurrentAdviser, db: DbSession, now: Now) -> ClientListResponse:
    clients = service.list_clients(db, user=user, now=now)
    return ClientListResponse(clients=[ClientResponse.from_client(c) for c in clients])


@router.get("/{client_id}")
def get_client(
    client_id: uuid.UUID, user: CurrentAdviser, db: DbSession, now: Now
) -> ClientResponse:
    client = service.view_client(db, user=user, client_id=client_id, now=now)
    return ClientResponse.from_client(client)


@router.patch("/{client_id}")
def update_client(
    client_id: uuid.UUID,
    body: ClientUpdate,
    user: CurrentAdviser,
    db: DbSession,
    now: Now,
) -> ClientResponse:
    client = service.update_client(
        db,
        user=user,
        client_id=client_id,
        changes=body.to_column_changes(),
        now=now,
    )
    return ClientResponse.from_client(client)
