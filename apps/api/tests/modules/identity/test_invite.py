"""Viewing and regenerating a firm's invite code."""

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.identity.service import INVITE_CODE_ALPHABET
from tests.auth_helpers import TEST_PASSWORD, logged_in_adviser
from tests.conftest import Clock
from tests.factories import as_owner, make_firm


def sign_up_with(client: TestClient, invite_code: str, email: str) -> int:
    response = client.post(
        "/auth/signup",
        json={
            "invite_code": invite_code,
            "email": email,
            "full_name": "New Adviser",
            "password": TEST_PASSWORD,
        },
    )
    return response.status_code


def test_adviser_sees_their_firms_invite_code(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = logged_in_adviser(client, db, clock)

    response = client.get("/firm/invite")

    assert response.status_code == 200
    assert response.json() == {"invite_code": adviser.firm.invite_code}


def test_invite_code_needs_a_full_login(client: TestClient, clock: Clock) -> None:
    assert client.get("/firm/invite").status_code == 401
    assert client.post("/firm/invite/regenerate").status_code == 401


def test_each_adviser_sees_only_their_own_firms_code(
    client: TestClient, db: Session, clock: Clock
) -> None:
    firm_a = make_firm(db, name="Firm A")
    firm_b = make_firm(db, name="Firm B")

    logged_in_adviser(client, db, clock, firm=firm_a)
    assert client.get("/firm/invite").json()["invite_code"] == firm_a.invite_code

    logged_in_adviser(client, db, clock, firm=firm_b)
    assert client.get("/firm/invite").json()["invite_code"] == firm_b.invite_code


def test_regenerating_gives_a_new_code(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = logged_in_adviser(client, db, clock)
    old_code = adviser.firm.invite_code

    response = client.post("/firm/invite/regenerate")

    assert response.status_code == 200
    new_code = response.json()["invite_code"]
    assert new_code != old_code
    assert len(new_code) == 12
    assert set(new_code) <= set(INVITE_CODE_ALPHABET)
    assert client.get("/firm/invite").json() == {"invite_code": new_code}


def test_old_code_stops_working_and_new_one_works(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = logged_in_adviser(client, db, clock)
    old_code = adviser.firm.invite_code
    new_code = client.post("/firm/invite/regenerate").json()["invite_code"]
    client.post("/auth/logout")

    assert sign_up_with(client, old_code, "first@example.com") == 400
    assert sign_up_with(client, new_code, "second@example.com") == 201


def test_regenerating_does_not_touch_other_firms(
    client: TestClient, db: Session, clock: Clock
) -> None:
    other_firm = make_firm(db, name="Other Firm")
    other_code = other_firm.invite_code
    logged_in_adviser(client, db, clock)

    client.post("/firm/invite/regenerate")

    with as_owner(db):
        db.refresh(other_firm)
        assert other_firm.invite_code == other_code
