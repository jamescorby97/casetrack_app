"""Helpers that insert real rows into the test database.

Every value has a sensible fake default, so a test only spells out the fields
it cares about. Uses fake data only: never real client or adviser details.
"""

import secrets

from sqlalchemy.orm import Session

from app.modules.identity.models import Adviser, Firm
from app.modules.identity.service import generate_invite_code


def make_firm(db: Session, *, name: str = "Example Mortgages Ltd") -> Firm:
    firm = Firm(name=name, invite_code=generate_invite_code())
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
    adviser = Adviser(
        firm_id=firm.id,
        email=email or f"adviser-{secrets.token_hex(4)}@example.com",
        full_name=full_name,
        password_hash=password_hash,
    )
    db.add(adviser)
    db.flush()
    return adviser
