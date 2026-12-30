"""Business rules for clients.

Every function runs as the logged-in adviser: row-level security already
limits the database to their own clients, and every query here ALSO filters by
adviser explicitly, so a mistake in either layer alone can't leak data.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound
from app.modules.audit.service import AuditAction, record
from app.modules.clients.models import Client
from app.modules.identity.service import SessionContext

DUPLICATE_REFERENCE_MESSAGE = "You already have a client with this client reference."
NOT_FOUND_MESSAGE = "Client not found."


def create_client(
    db: Session, *, user: SessionContext, columns: dict[str, str | None], now: datetime
) -> Client:
    client = Client(
        firm_id=user.firm_id,
        adviser_id=user.adviser_id,
        created_at=now,
        updated_at=now,
        **columns,
    )
    db.add(client)
    _save(db)
    record(
        db,
        AuditAction.CLIENT_CREATED,
        now=now,
        entity_type="client",
        entity_id=client.id,
    )
    return client


def view_client(
    db: Session, *, user: SessionContext, client_id: uuid.UUID, now: datetime
) -> Client:
    """One client, recorded in the audit log as viewed."""
    client = _get_own_client(db, user, client_id)
    record(
        db,
        AuditAction.CLIENT_VIEWED,
        now=now,
        entity_type="client",
        entity_id=client.id,
    )
    return client


def list_clients(db: Session, *, user: SessionContext, now: datetime) -> list[Client]:
    """The adviser's clients by surname. Recorded as viewed: a list shows names too."""
    clients = list(
        db.scalars(
            select(Client)
            .where(Client.adviser_id == user.adviser_id)
            .order_by(
                func.lower(Client.first_applicant_last_name),
                func.lower(Client.first_applicant_first_name),
                Client.id,
            )
        )
    )
    record(db, AuditAction.CLIENT_LIST_VIEWED, now=now, details={"count": len(clients)})
    return clients


def update_client(
    db: Session,
    *,
    user: SessionContext,
    client_id: uuid.UUID,
    changes: dict[str, str | None],
    now: datetime,
) -> Client:
    client = _get_own_client(db, user, client_id)
    changed_fields = sorted(
        column for column, value in changes.items() if getattr(client, column) != value
    )
    if not changed_fields:
        return client
    for column in changed_fields:
        setattr(client, column, changes[column])
    client.updated_at = now
    _save(db)
    # Which fields changed, never their old or new values (see CLAUDE.md).
    record(
        db,
        AuditAction.CLIENT_UPDATED,
        now=now,
        entity_type="client",
        entity_id=client.id,
        details={"fields": changed_fields},
    )
    return client


def require_own_client(
    db: Session, *, user: SessionContext, client_id: uuid.UUID
) -> None:
    """For other modules (e.g. cases): 404 unless this is the adviser's own client.

    Doesn't record a view: it only checks ownership, it doesn't show the client.
    """
    _get_own_client(db, user, client_id)


@dataclass(frozen=True)
class ClientSummary:
    """What other modules may show about a client in a list (e.g. the pipeline)."""

    name: str  # "Pat Evans", or "Pat Evans & Sam Evans" for two applicants
    client_reference: str | None


def summaries(
    db: Session, *, user: SessionContext, client_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, ClientSummary]:
    """Names and references for the adviser's own clients among these IDs.

    Doesn't record a view: the caller records the list it shows them in.
    """
    if not client_ids:
        return {}
    clients = db.scalars(
        select(Client).where(
            Client.adviser_id == user.adviser_id, Client.id.in_(client_ids)
        )
    )
    return {
        c.id: ClientSummary(
            name=_household_name(c), client_reference=c.client_reference
        )
        for c in clients
    }


def _household_name(client: Client) -> str:
    first = f"{client.first_applicant_first_name} {client.first_applicant_last_name}"
    if client.second_applicant_first_name is None:
        return first
    second = f"{client.second_applicant_first_name} {client.second_applicant_last_name}"
    return f"{first} & {second}"


def _get_own_client(db: Session, user: SessionContext, client_id: uuid.UUID) -> Client:
    client = db.scalar(
        select(Client).where(
            Client.id == client_id, Client.adviser_id == user.adviser_id
        )
    )
    if client is None:
        # Also what another adviser's client looks like: it isn't theirs to see.
        raise NotFound(NOT_FOUND_MESSAGE)
    return client


def _save(db: Session) -> None:
    try:
        db.flush()
    except IntegrityError as error:
        constraint = getattr(getattr(error.orig, "diag", None), "constraint_name", None)
        if constraint == "uq_clients_adviser_id_client_reference":
            raise Conflict(DUPLICATE_REFERENCE_MESSAGE) from None
        raise
