"""act_as_adviser: how scripts act as one adviser, under row-level security."""

from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.modules.clients import service as clients
from app.modules.identity import service
from tests import factories


def test_acts_as_the_adviser_with_that_email(db: Session) -> None:
    firm = factories.make_firm(db)
    sam = factories.make_adviser(db, firm, email="sam@example.com")
    colleague = factories.make_adviser(db, firm, email="alex@example.com")
    factories.make_client(db, sam, last_name="Sams-Client")
    factories.make_client(db, colleague, last_name="Alexs-Client")
    db.flush()

    user = service.act_as_adviser(db, email="  SAM@example.com ")

    assert user is not None
    assert (user.adviser_id, user.firm_id) == (sam.id, firm.id)
    assert user.session_id == service.NO_SESSION
    assert user.two_factor_completed is False
    # Sees Sam's clients only, not a colleague's in the same firm.
    names = [
        c.first_applicant_last_name
        for c in clients.list_clients(db, user=user, now=datetime.now(UTC))
    ]
    assert names == ["Sams-Client"]


def test_unknown_email_is_none(db: Session) -> None:
    factories.make_adviser(db, factories.make_firm(db), email="sam@example.com")
    db.flush()

    assert service.act_as_adviser(db, email="nobody@example.com") is None
