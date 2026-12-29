"""Clients through the real API: creating, viewing, listing and editing."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from tests.audit_helpers import audit_events
from tests.auth_helpers import logged_in_adviser
from tests.conftest import Clock

SAM = {
    "first_name": "Sam",
    "last_name": "Example",
    "email": "sam@example.com",
    "phone": "07700 900123",
}
JO = {"first_name": "Jo", "last_name": "Example", "email": None, "phone": None}


def create(client: TestClient, **body: Any) -> Any:
    return client.post("/clients", json={"first_applicant": SAM} | body)


# --- Creating ---


def test_create_with_one_applicant(
    client: TestClient, db: Session, clock: Clock
) -> None:
    logged_in_adviser(client, db, clock)

    response = create(client, client_reference="CLA000123")

    assert response.status_code == 201
    data = response.json()
    assert data["client_reference"] == "CLA000123"
    assert data["first_applicant"] == SAM
    assert data["second_applicant"] is None
    uuid.UUID(data["id"])


def test_create_a_joint_household(
    client: TestClient, db: Session, clock: Clock
) -> None:
    logged_in_adviser(client, db, clock)

    response = create(client, second_applicant=JO)

    assert response.status_code == 201
    assert response.json()["second_applicant"] == JO


def test_minimal_client_needs_only_names(
    client: TestClient, db: Session, clock: Clock
) -> None:
    logged_in_adviser(client, db, clock)

    response = client.post(
        "/clients", json={"first_applicant": {"first_name": "A", "last_name": "B"}}
    )

    assert response.status_code == 201
    assert response.json()["client_reference"] is None
    assert response.json()["first_applicant"]["email"] is None


def test_reference_is_trimmed_and_uppercased(
    client: TestClient, db: Session, clock: Clock
) -> None:
    logged_in_adviser(client, db, clock)

    response = create(client, client_reference="  cla000123 ")

    assert response.json()["client_reference"] == "CLA000123"


def test_blank_optional_fields_are_stored_as_empty(
    client: TestClient, db: Session, clock: Clock
) -> None:
    logged_in_adviser(client, db, clock)

    response = create(
        client,
        client_reference="  ",
        first_applicant=SAM | {"email": "", "phone": "   "},
    )

    assert response.status_code == 201
    assert response.json()["client_reference"] is None
    assert response.json()["first_applicant"]["email"] is None
    assert response.json()["first_applicant"]["phone"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"first_applicant": SAM | {"first_name": ""}},
        {"first_applicant": SAM | {"last_name": "  "}},
        {"first_applicant": SAM | {"email": "not-an-email"}},
        {"first_applicant": SAM | {"phone": "0" * 33}},
        {"first_applicant": SAM, "second_applicant": {"first_name": "Jo"}},
        {"first_applicant": SAM, "client_reference": "CLA 000123"},
        {"first_applicant": SAM, "client_reference": "X" * 33},
        {},
    ],
)
def test_invalid_clients_are_rejected(
    client: TestClient, db: Session, clock: Clock, body: dict[str, Any]
) -> None:
    logged_in_adviser(client, db, clock)

    assert client.post("/clients", json=body).status_code == 422


def test_duplicate_reference_is_rejected(
    client: TestClient, db: Session, clock: Clock
) -> None:
    logged_in_adviser(client, db, clock)
    create(client, client_reference="CLA000123")

    response = create(client, client_reference="cla000123")

    assert response.status_code == 409
    assert response.json() == {
        "detail": "You already have a client with this client reference."
    }


def test_many_clients_can_have_no_reference(
    client: TestClient, db: Session, clock: Clock
) -> None:
    logged_in_adviser(client, db, clock)

    assert create(client).status_code == 201
    assert create(client).status_code == 201


def test_another_adviser_can_use_the_same_reference(
    client: TestClient, db: Session, clock: Clock
) -> None:
    first = logged_in_adviser(client, db, clock)
    create(client, client_reference="CLA000123")

    logged_in_adviser(client, db, clock, firm=first.firm)  # a colleague

    assert create(client, client_reference="CLA000123").status_code == 201


# --- Viewing and listing ---


def test_view_a_client(client: TestClient, db: Session, clock: Clock) -> None:
    logged_in_adviser(client, db, clock)
    created = create(client).json()

    response = client.get(f"/clients/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_unknown_client_is_404(client: TestClient, db: Session, clock: Clock) -> None:
    logged_in_adviser(client, db, clock)

    response = client.get(f"/clients/{uuid.uuid4()}")

    assert response.status_code == 404
    assert response.json() == {"detail": "Client not found."}


def test_list_is_sorted_by_surname_then_first_name(
    client: TestClient, db: Session, clock: Clock
) -> None:
    logged_in_adviser(client, db, clock)
    for first, last in [("Zoe", "brown"), ("Amy", "Brown"), ("Bob", "Adams")]:
        client.post(
            "/clients",
            json={"first_applicant": {"first_name": first, "last_name": last}},
        )

    response = client.get("/clients")

    names = [c["first_applicant"]["first_name"] for c in response.json()["clients"]]
    assert names == ["Bob", "Amy", "Zoe"]


def test_everything_needs_a_login(client: TestClient, clock: Clock) -> None:
    some_id = uuid.uuid4()
    assert client.post("/clients", json={"first_applicant": SAM}).status_code == 401
    assert client.get("/clients").status_code == 401
    assert client.get(f"/clients/{some_id}").status_code == 401
    assert client.patch(f"/clients/{some_id}", json={}).status_code == 401


# --- Editing ---


def test_edit_changes_only_what_is_sent(
    client: TestClient, db: Session, clock: Clock
) -> None:
    logged_in_adviser(client, db, clock)
    created = create(client, client_reference="CLA000123", second_applicant=JO).json()
    clock.advance(minutes=5)

    response = client.patch(
        f"/clients/{created['id']}",
        json={"first_applicant": SAM | {"phone": "07700 900999"}},
    )

    data = response.json()
    assert response.status_code == 200
    assert data["first_applicant"]["phone"] == "07700 900999"
    assert data["client_reference"] == "CLA000123"
    assert data["second_applicant"] == JO
    assert data["updated_at"] > created["updated_at"]


def test_add_and_remove_a_second_applicant(
    client: TestClient, db: Session, clock: Clock
) -> None:
    logged_in_adviser(client, db, clock)
    client_id = create(client).json()["id"]

    added = client.patch(f"/clients/{client_id}", json={"second_applicant": JO})
    removed = client.patch(f"/clients/{client_id}", json={"second_applicant": None})

    assert added.json()["second_applicant"] == JO
    assert removed.json()["second_applicant"] is None


def test_clear_the_reference(client: TestClient, db: Session, clock: Clock) -> None:
    logged_in_adviser(client, db, clock)
    client_id = create(client, client_reference="CLA000123").json()["id"]

    response = client.patch(f"/clients/{client_id}", json={"client_reference": None})

    assert response.json()["client_reference"] is None


def test_first_applicant_cannot_be_removed(
    client: TestClient, db: Session, clock: Clock
) -> None:
    logged_in_adviser(client, db, clock)
    client_id = create(client).json()["id"]

    response = client.patch(f"/clients/{client_id}", json={"first_applicant": None})

    assert response.status_code == 422


def test_editing_to_a_duplicate_reference_is_rejected(
    client: TestClient, db: Session, clock: Clock
) -> None:
    logged_in_adviser(client, db, clock)
    create(client, client_reference="CLA000001")
    client_id = create(client, client_reference="CLA000002").json()["id"]

    response = client.patch(
        f"/clients/{client_id}", json={"client_reference": "CLA000001"}
    )

    assert response.status_code == 409


def test_edit_with_no_real_change_keeps_updated_at(
    client: TestClient, db: Session, clock: Clock
) -> None:
    logged_in_adviser(client, db, clock)
    created = create(client).json()
    clock.advance(minutes=5)

    response = client.patch(f"/clients/{created['id']}", json={"first_applicant": SAM})

    assert response.json()["updated_at"] == created["updated_at"]


# --- Audit log ---


def test_audit_events(client: TestClient, db: Session, clock: Clock) -> None:
    adviser = logged_in_adviser(client, db, clock)
    client_id = create(client).json()["id"]
    client.get(f"/clients/{client_id}")
    client.get("/clients")
    client.patch(
        f"/clients/{client_id}",
        json={"client_reference": "CLA000123", "second_applicant": JO},
    )

    events = [e for e in audit_events(db, adviser.id) if e.action.startswith("client")]
    by_action = {e.action: e for e in events}
    assert set(by_action) == {
        "client.created",
        "client.viewed",
        "client_list.viewed",
        "client.updated",
    }
    assert str(by_action["client.viewed"].entity_id) == client_id
    assert by_action["client_list.viewed"].details == {"count": 1}
    # Field names only, never the values.
    assert by_action["client.updated"].details == {
        "fields": [
            "client_reference",
            "second_applicant_first_name",
            "second_applicant_last_name",
        ]
    }


def test_rejected_create_records_nothing(
    client: TestClient, db: Session, clock: Clock
) -> None:
    adviser = logged_in_adviser(client, db, clock)
    create(client, client_reference="CLA000123")

    create(client, client_reference="CLA000123")  # duplicate: rolled back

    created = [e for e in audit_events(db, adviser.id) if e.action == "client.created"]
    assert len(created) == 1
