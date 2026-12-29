"""Helpers that insert real rows into the test database.

Every value has a sensible fake default, so a test only spells out the fields
it cares about. Uses fake data only: never real client or adviser details.

Tests run as the app role under row-level security, so each factory first acts
as the firm/adviser it's creating (exactly as sign-up does). Afterwards the
test is "acting as" the last thing created; use `act_as` to switch, or
`as_owner` to inspect the whole database.
"""

import secrets
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.firm_context import set_context
from app.modules.cases.models import Case, MortgageType, Stage
from app.modules.clients.models import Client
from app.modules.identity.models import Adviser, Firm
from app.modules.identity.service import generate_invite_code


def make_firm(db: Session, *, name: str = "Example Mortgages Ltd") -> Firm:
    firm_id = uuid.uuid4()
    set_context(db, firm_id=firm_id, adviser_id=None)
    firm = Firm(id=firm_id, name=name, invite_code=generate_invite_code())
    db.add(firm)
    db.flush()
    return firm


def make_adviser(
    db: Session,
    firm: Firm,
    *,
    email: str | None = None,
    full_name: str = "Alex Example",
    password_hash: str = "not-a-real-hash",
) -> Adviser:
    adviser_id = uuid.uuid4()
    set_context(db, firm_id=firm.id, adviser_id=adviser_id)
    adviser = Adviser(
        id=adviser_id,
        firm_id=firm.id,
        email=email or f"adviser-{secrets.token_hex(4)}@example.com",
        full_name=full_name,
        password_hash=password_hash,
    )
    db.add(adviser)
    db.flush()
    return adviser


def make_client(
    db: Session,
    adviser: Adviser,
    *,
    client_reference: str | None = None,
    first_name: str = "Pat",
    last_name: str = "Example",
) -> Client:
    """A client owned by this adviser (fake data only)."""
    act_as(db, adviser)
    now = datetime.now(UTC)
    client = Client(
        firm_id=adviser.firm_id,
        adviser_id=adviser.id,
        client_reference=client_reference,
        first_applicant_first_name=first_name,
        first_applicant_last_name=last_name,
        created_at=now,
        updated_at=now,
    )
    db.add(client)
    db.flush()
    return client


def make_case(
    db: Session,
    client: Client,
    *,
    stage: Stage = Stage.NEW_LEAD,
    mortgage_type: MortgageType = MortgageType.REMORTGAGE,
) -> Case:
    """A case for this client, owned by the client's adviser (fake data only)."""
    set_context(db, firm_id=client.firm_id, adviser_id=client.adviser_id)
    now = datetime.now(UTC)
    case = Case(
        firm_id=client.firm_id,
        adviser_id=client.adviser_id,
        client_id=client.id,
        mortgage_type=mortgage_type,
        stage=stage,
        created_at=now,
        updated_at=now,
    )
    db.add(case)
    db.flush()
    return case


def act_as(db: Session, adviser: Adviser) -> None:
    """See the database as this adviser would (row-level security applies)."""
    set_context(db, firm_id=adviser.firm_id, adviser_id=adviser.id)


@contextmanager
def as_owner(db: Session) -> Iterator[None]:
    """Inspect the whole database, ignoring row-level security.

    Only for checking results (e.g. "no firm was created"), never for setting
    up data the app then relies on, or testing what the app can see.
    """
    db.flush()
    db.execute(text("RESET ROLE"))
    yield
    # Only on a normal exit: after a database error the transaction has failed
    # and is rolled back at the end of the test anyway.
    db.flush()
    db.execute(text("SET LOCAL ROLE casetrack_app"))
