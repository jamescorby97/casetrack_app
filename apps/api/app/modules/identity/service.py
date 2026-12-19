"""Business rules for firms and advisers.

Other modules must use the functions here, never the identity models directly.
"""

import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import BadRequest, Conflict, InvalidInput
from app.core.passwords import password_problem
from app.core.security import hash_password
from app.modules.identity.models import Adviser, Firm

# Capitals and digits without look-alikes (no 0/O, 1/I/L), so codes are easy
# to read out and type. 31 characters ** 12 is about 10^18 possible codes.
INVITE_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
INVITE_CODE_LENGTH = 12


def generate_invite_code() -> str:
    return "".join(
        secrets.choice(INVITE_CODE_ALPHABET) for _ in range(INVITE_CODE_LENGTH)
    )


def normalise_invite_code(code: str) -> str:
    """Ignore case, spaces and dashes, so `abcd-efgh-jkmn` matches ABCDEFGHJKMN."""
    return code.replace(" ", "").replace("-", "").upper()


def normalise_email(email: str) -> str:
    return email.strip().lower()


def sign_up_new_firm(
    db: Session, *, firm_name: str, email: str, full_name: str, password: str
) -> Adviser:
    """Create a firm and its first adviser."""
    _check_password(password)
    firm = Firm(name=firm_name.strip(), invite_code=generate_invite_code())
    db.add(firm)
    db.flush()
    # If the email is taken this raises, and the whole request (firm included)
    # is rolled back by the per-request transaction.
    return _create_adviser(
        db, firm=firm, email=email, full_name=full_name, password=password
    )


def sign_up_with_invite(
    db: Session, *, invite_code: str, email: str, full_name: str, password: str
) -> Adviser:
    """Create an adviser in the firm that owns this invite code."""
    _check_password(password)
    firm = db.scalar(
        select(Firm).where(Firm.invite_code == normalise_invite_code(invite_code))
    )
    if firm is None:
        raise BadRequest("Invite code not recognised.")
    return _create_adviser(
        db, firm=firm, email=email, full_name=full_name, password=password
    )


def _check_password(password: str) -> None:
    if problem := password_problem(password):
        raise InvalidInput(problem)


def _create_adviser(
    db: Session, *, firm: Firm, email: str, full_name: str, password: str
) -> Adviser:
    adviser = Adviser(
        firm=firm,
        email=normalise_email(email),
        full_name=full_name.strip(),
        password_hash=hash_password(password),
    )
    db.add(adviser)
    try:
        # Rely on the database's unique constraint rather than checking first:
        # a check-then-insert could let two simultaneous sign-ups both through.
        db.flush()
    except IntegrityError as error:
        if getattr(error.orig, "diag", None) and (
            error.orig.diag.constraint_name == "uq_advisers_email"  # type: ignore[union-attr]
        ):
            raise Conflict("An account with this email already exists.") from None
        raise
    return adviser
