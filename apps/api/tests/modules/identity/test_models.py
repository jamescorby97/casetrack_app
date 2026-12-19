"""Tests for the firms and advisers tables.

These check the rules the database itself enforces (unique emails, lowercase
emails, every adviser in a real firm), so they hold even if service code has a
bug. Each failing insert is the last statement in its test: after an error,
Postgres refuses further statements until the transaction is rolled back,
which the fixtures do at the end of the test.
"""

import uuid

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.firm_context import set_context
from app.modules.identity.models import Adviser, Firm
from tests.factories import as_owner, make_adviser, make_firm


def test_firm_gets_id_and_created_at(db: Session) -> None:
    firm = make_firm(db)
    db.refresh(firm)  # load created_at, which the database fills in

    assert isinstance(firm.id, uuid.UUID)
    assert firm.created_at is not None
    assert firm.created_at.tzinfo is not None  # stored with a timezone (UTC)


def test_adviser_defaults(db: Session) -> None:
    adviser = make_adviser(db, make_firm(db))
    db.refresh(adviser)

    assert isinstance(adviser.id, uuid.UUID)
    assert adviser.is_active is True
    assert adviser.totp_enabled is False
    assert adviser.totp_secret is None
    assert adviser.last_login_at is None
    assert adviser.created_at is not None


def test_firm_names_do_not_have_to_be_unique(db: Session) -> None:
    make_firm(db, name="Smith Mortgages")
    make_firm(db, name="Smith Mortgages")

    with as_owner(db):
        assert db.query(Firm).filter_by(name="Smith Mortgages").count() == 2


def test_invite_codes_must_be_unique(db: Session) -> None:
    first = make_firm(db, name="First")
    second = make_firm(db, name="Second")  # now acting as the second firm

    second.invite_code = first.invite_code
    with pytest.raises(IntegrityError, match="uq_firms_invite_code"):
        db.flush()


def test_email_is_unique_across_all_firms(db: Session) -> None:
    make_adviser(db, make_firm(db), email="sam@example.com")

    with pytest.raises(IntegrityError, match="uq_advisers_email"):
        make_adviser(db, make_firm(db), email="sam@example.com")


def test_email_must_be_stored_in_lowercase(db: Session) -> None:
    with pytest.raises(IntegrityError, match="ck_advisers_email_lowercase"):
        make_adviser(db, make_firm(db), email="Sam@Example.com")


def test_adviser_must_belong_to_an_existing_firm(db: Session) -> None:
    missing_firm_id, adviser_id = uuid.uuid4(), uuid.uuid4()  # no such firm
    set_context(db, firm_id=missing_firm_id, adviser_id=adviser_id)
    db.add(
        Adviser(
            id=adviser_id,
            firm_id=missing_firm_id,
            email="nofirm@example.com",
            full_name="No Firm",
            password_hash="x",
        )
    )

    with pytest.raises(IntegrityError, match="fk_advisers_firm_id_firms"):
        db.flush()


def test_firm_with_advisers_cannot_be_deleted(db: Session) -> None:
    firm = make_firm(db)
    make_adviser(db, firm)

    db.delete(firm)
    with pytest.raises(IntegrityError, match="fk_advisers_firm_id_firms"):
        db.flush()
