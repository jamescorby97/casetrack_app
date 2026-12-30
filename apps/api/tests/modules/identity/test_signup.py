"""Sign-up, tested through the real API and the real test database."""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import check_password
from app.modules.identity.models import Adviser, Firm
from app.modules.identity.service import INVITE_CODE_ALPHABET
from tests.conftest import Clock
from tests.factories import as_owner, make_adviser, make_firm

PASSWORD = "blue-kettle-river-42"


def new_firm_body(**overrides: Any) -> dict[str, Any]:
    body = {
        "firm_name": "Example Mortgages Ltd",
        "email": "sam@example.com",
        "full_name": "Sam Example",
        "password": PASSWORD,
    }
    return body | overrides


def invite_body(invite_code: str, **overrides: Any) -> dict[str, Any]:
    body = {
        "invite_code": invite_code,
        "email": "jo@example.com",
        "full_name": "Jo Example",
        "password": PASSWORD,
    }
    return body | overrides


def count(db: Session, model: type[Firm] | type[Adviser]) -> int:
    """How many rows in the WHOLE table, ignoring row-level security."""
    with as_owner(db):
        return db.scalar(select(func.count()).select_from(model)) or 0


# --- Creating a new firm ---


def test_sign_up_creates_firm_and_first_adviser(
    client: TestClient, db: Session
) -> None:
    response = client.post("/auth/signup", json=new_firm_body())

    assert response.status_code == 201
    data = response.json()
    assert data["email"] == "sam@example.com"
    assert data["full_name"] == "Sam Example"
    assert data["firm_name"] == "Example Mortgages Ltd"

    adviser = db.get(Adviser, data["adviser_id"])
    assert adviser is not None
    assert str(adviser.firm_id) == data["firm_id"]
    firm = db.get(Firm, data["firm_id"])
    assert firm is not None
    assert len(firm.invite_code) == 12
    assert set(firm.invite_code) <= set(INVITE_CODE_ALPHABET)


def test_password_is_stored_as_a_hash(client: TestClient, db: Session) -> None:
    data = client.post("/auth/signup", json=new_firm_body()).json()

    adviser = db.get(Adviser, data["adviser_id"])
    assert adviser is not None
    assert adviser.password_hash != PASSWORD
    assert check_password(PASSWORD, adviser.password_hash).valid


def test_response_never_contains_password_or_hash(client: TestClient) -> None:
    response = client.post("/auth/signup", json=new_firm_body())

    assert PASSWORD not in response.text
    assert "argon2" not in response.text


def test_email_is_stored_lowercase_and_trimmed(client: TestClient) -> None:
    response = client.post(
        "/auth/signup", json=new_firm_body(email="  Sam@Example.COM ")
    )

    assert response.status_code == 201
    assert response.json()["email"] == "sam@example.com"


def test_names_are_trimmed(client: TestClient) -> None:
    response = client.post(
        "/auth/signup",
        json=new_firm_body(full_name="  Sam Example ", firm_name=" Example Ltd "),
    )

    assert response.json()["full_name"] == "Sam Example"
    assert response.json()["firm_name"] == "Example Ltd"


# --- Joining with an invite code ---


def test_sign_up_with_invite_joins_that_firm(client: TestClient, db: Session) -> None:
    firm = make_firm(db)

    response = client.post("/auth/signup", json=invite_body(firm.invite_code))

    assert response.status_code == 201
    assert response.json()["firm_id"] == str(firm.id)
    assert count(db, Firm) == 1  # no new firm created


def test_invite_code_ignores_case_spaces_and_dashes(
    client: TestClient, db: Session
) -> None:
    firm = make_firm(db)
    firm.invite_code = "ABCDEFGHJKMN"
    db.flush()

    response = client.post("/auth/signup", json=invite_body(" abcd-efgh-jkmn "))

    assert response.status_code == 201
    assert response.json()["firm_id"] == str(firm.id)


def test_unknown_invite_code_is_rejected(client: TestClient, db: Session) -> None:
    make_firm(db)

    response = client.post("/auth/signup", json=invite_body("NOTAREALCODE"))

    assert response.status_code == 400
    assert response.json() == {"detail": "Invite code not recognised."}
    assert count(db, Adviser) == 0


# --- Email already in use ---


def test_email_already_used_is_rejected(client: TestClient, db: Session) -> None:
    make_adviser(db, make_firm(db), email="sam@example.com")

    response = client.post("/auth/signup", json=new_firm_body(email="SAM@example.com"))

    assert response.status_code == 409
    assert response.json() == {"detail": "An account with this email already exists."}


def test_failed_sign_up_leaves_no_half_created_firm(
    client: TestClient, db: Session
) -> None:
    # The firm is inserted before the adviser. When the adviser fails, the
    # firm must be rolled back too.
    make_adviser(db, make_firm(db), email="sam@example.com")
    firms_before = count(db, Firm)

    client.post("/auth/signup", json=new_firm_body(firm_name="Should Not Exist"))

    assert count(db, Firm) == firms_before
    with as_owner(db):
        assert db.scalar(select(Firm).where(Firm.name == "Should Not Exist")) is None


# --- Password rules ---


@pytest.mark.parametrize(
    ("password", "message"),
    [
        ("short", "Password must be at least 12 characters."),
        ("x" * 129, "Password must be at most 128 characters."),
        (
            "Qwerty123456",
            "This password is too common. Please choose a different one.",
        ),
    ],
)
def test_weak_passwords_are_rejected(
    client: TestClient, db: Session, password: str, message: str
) -> None:
    response = client.post("/auth/signup", json=new_firm_body(password=password))

    assert response.status_code == 422
    assert response.json() == {"detail": message}
    assert count(db, Firm) == 0
    assert count(db, Adviser) == 0


def test_without_a_firm_name_the_firm_is_named_after_the_adviser(
    client: TestClient, db: Session
) -> None:
    # What the web app sends: each adviser signs up as themselves.
    body = {k: v for k, v in new_firm_body().items() if k != "firm_name"}

    response = client.post("/auth/signup", json=body)

    assert response.status_code == 201
    assert response.json()["firm_name"] == "Sam Example"
    assert count(db, Firm) == 1


# --- Invalid requests ---


def test_cannot_send_both_firm_name_and_invite_code(
    client: TestClient, db: Session
) -> None:
    make_firm(db)
    both = new_firm_body(invite_code="ABCDEFGHJKMN")

    assert client.post("/auth/signup", json=both).status_code == 422


def test_validation_errors_never_echo_the_password(client: TestClient) -> None:
    both = new_firm_body(invite_code="ABCDEFGHJKMN")

    response = client.post("/auth/signup", json=both)

    assert response.status_code == 422
    assert PASSWORD not in response.text


@pytest.mark.parametrize("email", ["not-an-email", "", "sam@"])
def test_invalid_email_is_rejected(client: TestClient, email: str) -> None:
    response = client.post("/auth/signup", json=new_firm_body(email=email))

    assert response.status_code == 422


@pytest.mark.parametrize("field", ["email", "full_name", "password"])
def test_required_fields(client: TestClient, field: str) -> None:
    body = {k: v for k, v in new_firm_body().items() if k != field}

    assert client.post("/auth/signup", json=body).status_code == 422


def test_blank_full_name_is_rejected(client: TestClient) -> None:
    response = client.post("/auth/signup", json=new_firm_body(full_name="   "))

    assert response.status_code == 422


# --- Passwords are kept exactly as typed ---


def test_spaces_at_the_ends_of_a_password_are_kept(
    client: TestClient, clock: Clock
) -> None:
    password = "  blue kettle river  "
    client.post("/auth/signup", json=new_firm_body(password=password))

    exact = client.post(
        "/auth/login", json={"email": "sam@example.com", "password": password}
    )
    trimmed = client.post(
        "/auth/login", json={"email": "sam@example.com", "password": password.strip()}
    )

    assert exact.status_code == 200
    assert trimmed.status_code == 401
